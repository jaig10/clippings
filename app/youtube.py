from hashlib import sha256
import logging
from pathlib import Path
import re
import shutil
import subprocess
from typing import Literal
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from .diagnostics import IntakeError
from .intake import local_absolute
from .jobs import json_value, row, rows, utc_stamp

LOG = logging.getLogger("clippings.youtube")

Category = Literal["podcast", "gaming", "sports", "educational", "talking_head", "other", "unknown"]
ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
INGESTION_TRANSITIONS = {
    "QUEUED": {"RUNNING", "CANCELLED", "INTERRUPTED"},
    "RUNNING": {"SUCCEEDED", "FAILED", "CANCELLED", "INTERRUPTED"},
}
ACTIVE_INGESTIONS = "('QUEUED','RUNNING')"
SIGNED_URL_RE = re.compile(r"https?://[^\s'\"]*googlevideo\.com[^\s'\"]*", re.IGNORECASE)


class YouTubeIngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    category: Category = "unknown"


class SourceIngestionView(BaseModel):
    id: str
    status: str
    source_url: str
    youtube_video_id: str | None
    category: Category
    temporary_path: str | None
    source_id: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    cancel_requested_at: str | None
    cancelled_at: str | None
    error_code: str | None
    error_message: str | None


def parse_youtube_url(raw_url: str) -> tuple[str, str]:
    cleaned = raw_url.strip()
    if not cleaned or len(cleaned) > 2048 or any(ord(ch) < 32 for ch in cleaned):
        raise IntakeError("INPUT_REJECTED", "Supply a valid YouTube URL.", 422)
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError as exc:
        raise IntakeError("INPUT_REJECTED", "Supply a valid YouTube URL.", 422) from exc

    if parsed.scheme.lower() != "https" or parsed.username or parsed.password or port is not None:
        raise IntakeError("INPUT_REJECTED", "Only standard https YouTube URLs are supported.", 422)

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise IntakeError("INPUT_REJECTED", "The URL host is not an allowed YouTube domain.", 422)

    segments = [part for part in parsed.path.split("/") if part]
    video_id: str | None = None
    if host in {"youtu.be", "www.youtu.be"}:
        if len(segments) == 1:
            video_id = segments[0]
    elif segments == ["watch"]:
        values = parse_qs(parsed.query, keep_blank_values=False).get("v", [])
        if len(values) == 1:
            video_id = values[0]
    elif len(segments) == 2 and segments[0] in {"shorts", "live", "embed"}:
        video_id = segments[1]

    if not video_id or not VIDEO_ID_RE.fullmatch(video_id):
        raise IntakeError("INPUT_REJECTED", "Supply a direct YouTube video URL with a valid video ID.", 422)

    return f"https://www.youtube.com/watch?v={video_id}", video_id


def verify_yt_dlp(executable: Path | None):
    message = "yt-dlp is unavailable. Set CLIPPINGS_YT_DLP_PATH to a usable local yt-dlp executable."
    if executable is None:
        raise RuntimeError(message)
    try:
        if not local_absolute(executable) or not executable.is_file():
            raise RuntimeError(message)
        version = subprocess.run([str(executable), "--version"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(message) from exc
    if version.returncode != 0 or not version.stdout.strip():
        raise RuntimeError(message)


def get_ingestion(connection, ingestion_id: str) -> dict:
    item = row(connection, "SELECT * FROM source_ingestions WHERE id=:id", id=ingestion_id)
    if item is None:
        raise IntakeError("INGESTION_NOT_FOUND", "The source ingestion was not found.", 404)
    return dict(item)


def list_ingestions(db) -> list[dict]:
    with db.read() as session:
        return [dict(item) for item in rows(
            session, "SELECT * FROM source_ingestions ORDER BY created_at DESC, id DESC LIMIT 100"
        )]


def enqueue_youtube(connection, body: YouTubeIngestionRequest, key: str | None, settings) -> dict:
    yt_dlp = settings.media.yt_dlp_path
    if yt_dlp is None or not local_absolute(yt_dlp) or not yt_dlp.is_file():
        raise IntakeError(
            "MEDIA_TOOL_UNAVAILABLE",
            "yt-dlp is not configured on this server. Set CLIPPINGS_YT_DLP_PATH.",
            503,
        )

    canonical_url, video_id = parse_youtube_url(body.url)
    payload = {"source_url": canonical_url, "category": body.category}
    fingerprint = sha256(json_value(payload).encode()).hexdigest()

    if key is not None:
        existing = row(connection, "SELECT * FROM source_ingestions WHERE idempotency_key=:key", key=key)
        if existing is not None:
            if existing["request_fingerprint"] != fingerprint:
                raise IntakeError("IDEMPOTENCY_CONFLICT", "The idempotency key is in use.", 409)
            return dict(existing)

    duplicate = row(
        connection,
        f"SELECT id FROM source_ingestions WHERE source_url=:url AND status IN {ACTIVE_INGESTIONS}",
        url=canonical_url,
    )
    if duplicate is not None:
        raise IntakeError(
            "ACTIVE_INGESTION_EXISTS",
            "An active download for this YouTube video is already queued or running.",
            409,
            ingestion_id=duplicate["id"],
        )

    ingestion_id = str(uuid4())
    connection.execute(
        text("""
            INSERT INTO source_ingestions
                (id, status, source_url, youtube_video_id, category, created_at, idempotency_key, request_fingerprint)
            VALUES (:id, 'QUEUED', :url, :video_id, :category, :created_at, :key, :fingerprint)
        """),
        dict(
            id=ingestion_id,
            url=canonical_url,
            video_id=video_id,
            category=body.category,
            created_at=utc_stamp(),
            key=key,
            fingerprint=fingerprint,
        ),
    )
    return get_ingestion(connection, ingestion_id)


def request_cancel_ingestion(connection, ingestion_id: str) -> dict:
    item = get_ingestion(connection, ingestion_id)
    if item["status"] in INGESTION_TRANSITIONS:
        connection.execute(
            text("""
                UPDATE source_ingestions
                SET cancel_requested_at = COALESCE(cancel_requested_at, :now)
                WHERE id = :id
            """),
            {"now": utc_stamp(), "id": ingestion_id},
        )
    return get_ingestion(connection, ingestion_id)


def build_yt_dlp_command(
    yt_dlp_path: Path,
    ffmpeg_dir: Path,
    source_url: str,
    download_dir: Path,
    max_bytes: int,
    socket_timeout_seconds: float,
) -> list[str]:
    return [
        str(yt_dlp_path),
        "--no-playlist",
        "--no-config",
        "--no-warnings",
        "--restrict-filenames",
        "--newline",
        "--ffmpeg-location",
        str(ffmpeg_dir),
        "--max-filesize",
        str(max_bytes),
        "--socket-timeout",
        str(max(1, int(socket_timeout_seconds))),
        "-f",
        "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        str(download_dir / "%(id)s.%(ext)s"),
        "--",
        source_url,
    ]


def sanitize_yt_dlp_error(stderr_path: Path, exit_code: int) -> tuple[str, str]:
    text_out = ""
    if stderr_path.is_file():
        raw = stderr_path.read_text(encoding="utf-8", errors="replace")
        text_out = SIGNED_URL_RE.sub("<redacted-media-url>", raw)
    lower = text_out.lower()
    if "file is larger than max-filesize" in lower or "max-filesize" in lower:
        return "UPLOAD_TOO_LARGE", "The YouTube video exceeds the configured maximum file size."
    lines = [line.strip() for line in text_out.splitlines() if line.strip()]
    tail = lines[-1][:240] if lines else f"yt-dlp exited with code {exit_code}."
    return "DOWNLOAD_FAILED", tail


def locate_downloaded_media(download_dir: Path, allowed_extensions: set[str], max_bytes: int) -> tuple[Path, str]:
    ignored_suffixes = {".part", ".ytdl", ".tmp"}
    candidates = []
    for entry in sorted(download_dir.iterdir()):
        if not entry.is_file():
            continue
        suffix = entry.suffix.lower()
        if suffix in ignored_suffixes or ".part-" in entry.name.lower():
            continue
        candidates.append(entry)
    if len(candidates) != 1:
        raise IntakeError("INVALID_MEDIA", "yt-dlp did not produce a single complete video file.", 422)
    candidate = candidates[0].resolve(strict=True)
    if not candidate.is_relative_to(download_dir.resolve(strict=True)):
        raise IntakeError("INVALID_MEDIA", "Downloaded media escaped the ingestion directory.", 422)
    extension = candidate.suffix.lower().lstrip(".")
    if extension not in allowed_extensions:
        raise IntakeError("INVALID_MEDIA", "Downloaded video format is unsupported.", 415)
    size = candidate.stat().st_size
    if size <= 0:
        raise IntakeError("INVALID_MEDIA", "Downloaded video is empty.", 422)
    if size > max_bytes:
        raise IntakeError("UPLOAD_TOO_LARGE", "Downloaded video exceeds the configured size limit.", 413)
    return candidate, extension


def cleanup_ingestion_temp(download_dir: Path):
    if download_dir.is_dir():
        shutil.rmtree(download_dir, ignore_errors=True)
