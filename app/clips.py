from dataclasses import dataclass
from hashlib import sha256
import math
import os
from pathlib import Path
from uuid import uuid4

from .diagnostics import IntakeError
from .intake import CHUNK_BYTES, FORMATS, parse_probe, probe_command
from .jobs import json_value, utc_stamp
from .processes import ProcessCancelled, ProcessTimedOut


@dataclass(frozen=True)
class Artifact:
    path: Path
    native_reference: str | None = None
    title: str | None = None
    description: str | None = None
    source_start: float | None = None
    source_end: float | None = None
    transcript_text: str | None = None


def assert_not_cancelled(token):
    if token.is_set():
        raise ProcessCancelled


def digest_file(path, token):
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            assert_not_cancelled(token)
            digest.update(chunk)
    return digest.hexdigest()


def phase_b_directory(root, *parts):
    parent = root
    for part in parts:
        target = parent / part
        if target.resolve() != target:
            raise OSError("An application-managed directory was redirected.")
        target.mkdir(exist_ok=True)
        if target.resolve(strict=True) != target or target.stat().st_dev != root.stat().st_dev:
            raise OSError("An application-managed directory was redirected or moved to another volume.")
        parent = target
    return parent


def confined_file(root, candidate):
    resolved = candidate.resolve(strict=True)
    if resolved != candidate or not resolved.is_relative_to(root) or not resolved.is_file():
        raise IntakeError("INVALID_OUTPUT", "The artifact is outside its workspace or not a regular file.", 422)
    return resolved


def normalize_and_publish(artifact, claim, storage, raw, scratch, snapshot, runner, token, assert_owner):
    path = confined_file(raw, artifact.path)
    extension = path.suffix.lower().lstrip(".")
    size = path.stat().st_size
    if not size or extension not in FORMATS:
        raise IntakeError("INVALID_OUTPUT", "The candidate is empty or has an unsupported format.", 422)
    try:
        code, probe_log = runner(
            probe_command(snapshot["ffprobe_path"], path, extension), "ffprobe", snapshot["probe_timeout_seconds"],
        )
        if code:
            raise IntakeError("INVALID_OUTPUT", "FFprobe rejected the candidate.", 422)
        try:
            metadata = parse_probe(probe_log.read_bytes())
        except IntakeError as exc:
            raise IntakeError("INVALID_OUTPUT", "The candidate has no usable video metadata.", 422) from exc
        decode = [
            snapshot["ffmpeg_path"], "-nostdin", "-v", "error", "-xerror", "-err_detect", "explode",
            "-threads", str(snapshot["decode_threads"]), "-protocol_whitelist", "file",
            "-format_whitelist", FORMATS[extension], "-i", str(path), "-map", "0:V:0", "-map", "0:a?",
            "-f", "null", "-",
        ]
        code, _ = runner(decode, "decode", snapshot["decode_timeout_seconds"])
        if code:
            raise IntakeError("INVALID_OUTPUT", "FFmpeg full-decode validation failed.", 422)
    except ProcessTimedOut as exc:
        raise IntakeError("MEDIA_VALIDATION_TIMEOUT", "Candidate validation exceeded its deadline.", 422) from exc

    width, height = metadata["width"], metadata["height"]
    divider = math.gcd(width, height)
    orientation = "portrait" if width < height else "landscape" if width > height else "square"
    validation = {
        "orientation": orientation, "aspect_ratio": f"{width // divider}:{height // divider}",
        "ffprobe_exit_code": 0, "full_decode_exit_code": 0,
        "warnings": [] if metadata["has_audio"] else ["MISSING_AUDIO"],
    }

    source_start, source_end = artifact.source_start, artifact.source_end
    if any(value is not None and (not math.isfinite(value) or value < 0) for value in (source_start, source_end)):
        raise IntakeError("INVALID_OUTPUT", "The candidate reported an invalid source offset.", 422)
    if source_start is not None and source_end is not None and source_end < source_start:
        raise IntakeError("INVALID_OUTPUT", "The candidate reported reversed source offsets.", 422)

    clip_id = str(uuid4())
    staging = scratch / f"{clip_id}.{extension}.part"
    destination = phase_b_directory(storage.root, "clips") / f"{clip_id}.{extension}"
    expected_hash = digest_file(path, token)
    storage.preflight(size)
    with path.open("rb") as source, staging.open("xb") as target:
        for chunk in iter(lambda: source.read(CHUNK_BYTES), b""):
            assert_not_cancelled(token)
            target.write(chunk)
        target.flush()
        os.fsync(target.fileno())
    values = {
        "id": clip_id, "source_id": claim.source["id"], "job_id": claim.job["id"],
        "execution_id": claim.execution["id"], "engine_key": claim.execution["engine_key"],
        "file_path": destination.relative_to(storage.root).as_posix(), "sha256": expected_hash, "size_bytes": size,
        "source_start_seconds": source_start, "source_end_seconds": source_end,
        "duration_seconds": metadata["duration_seconds"], "width": width, "height": height,
        "fps": metadata["frame_rate"], "video_codec": metadata["video_codec"],
        "audio_codec": metadata["audio_codec"], "has_audio": metadata["has_audio"],
        "title": artifact.title, "description": artifact.description, "transcript_text": artifact.transcript_text,
        "validation_status": "VALID_WITH_WARNINGS" if validation["warnings"] else "VALID",
        "validation_json": json_value(validation), "raw_output_reference": artifact.native_reference,
        "created_at": utc_stamp(),
    }
    # Leave an execution-scoped receipt even if the process stops between rename and commit.
    with (scratch / f"{clip_id}.publication.json").open("x", encoding="utf-8") as receipt:
        receipt.write(json_value(values) + "\n")
        receipt.flush()
        os.fsync(receipt.fileno())

    def publish():
        assert_owner()
        assert_not_cancelled(token)
        if destination.exists():
            raise OSError("The generated clip path already exists.")
        os.replace(staging, destination)

    storage.retry(publish)
    if destination.stat().st_size != size or digest_file(destination, token) != expected_hash:
        raise IntakeError("INVALID_OUTPUT", "The published clip failed its integrity check.", 422)
    return values
