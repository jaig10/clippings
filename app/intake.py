import ctypes
import hashlib
import json
import logging
import math
import os
import shutil
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .diagnostics import IntakeError
from .settings import Settings

LOG = logging.getLogger("clippings.intake")
CHUNK_BYTES = 1024 * 1024
FORMATS = {"mp4": "mov", "mov": "mov", "mkv": "matroska,webm", "webm": "matroska,webm"}


def local_absolute(path: Path) -> bool:
    if not path.is_absolute():
        return False
    if os.name != "nt":
        return True
    return (
        len(path.drive) == 2
        and path.drive[1] == ":"
        and ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) in (2, 3, 6)
    )


def same_open_file(handle, expected: Path) -> bool:
    if os.name == "nt":
        import msvcrt
        from ctypes import wintypes

        get_path = ctypes.windll.kernel32.GetFinalPathNameByHandleW
        get_path.argtypes = (
            wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
        )
        get_path.restype = wintypes.DWORD
        buffer = ctypes.create_unicode_buffer(32768)
        size = get_path(msvcrt.get_osfhandle(handle.fileno()), buffer, len(buffer), 0)
        return 0 < size < len(buffer) and Path(buffer.value.removeprefix("\\\\?\\")) == expected
    return os.path.samestat(os.fstat(handle.fileno()), expected.stat())


class Storage:
    def __init__(self, settings: Settings):
        self.settings = settings
        root = settings.app.data_dir
        if not local_absolute(root):
            raise ValueError("Application data directory must be an absolute local path.")
        root.mkdir(parents=True, exist_ok=True)
        self.root = root.resolve(strict=True)
        if not local_absolute(self.root):
            raise ValueError("Application data directory must resolve to a local volume.")
        self.tmp = self.root / "tmp"
        self.sources = self.root / "sources"
        self.ingestions = self.root / "ingestions"
        spool = settings.uploads.spool_directory
        if spool is not None and (not local_absolute(spool) or spool.resolve() != self.tmp):
            raise ValueError("Upload spool directory must be the configured data directory's tmp folder.")
        for directory in (self.tmp, self.sources, self.ingestions):
            if directory.resolve() != directory:
                raise ValueError("Managed storage directories cannot be redirected.")
            directory.mkdir(exist_ok=True)
            if directory.resolve(strict=True) != directory or directory.stat().st_dev != self.root.stat().st_dev:
                raise ValueError("Managed storage directories must be on the data volume.")

        self.roots = []
        for path in settings.storage.allowed_import_roots:
            if not local_absolute(path) or not path.is_dir():
                raise ValueError("Every import root must be an existing absolute local directory.")
            canonical = path.resolve(strict=True)
            if not local_absolute(canonical):
                raise ValueError("Import roots cannot point to network storage.")
            self.roots.append(canonical)
        self.maximum = settings.uploads.max_upload_bytes
        self.reserve = int(settings.storage.minimum_free_space_gib * 1024**3)

    def preflight(self, pending_bytes: int = 0):
        free = shutil.disk_usage(self.tmp).free
        if free < self.reserve + pending_bytes:
            raise IntakeError(
                "INSUFFICIENT_DISK_SPACE", "Insufficient free space on the data volume.", 507,
                available_bytes=free, reserve_bytes=self.reserve,
            )

    def filename(self, name: str) -> str:
        if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
            raise IntakeError("INPUT_REJECTED", "Supply a valid video filename.", 422)
        if any(c in name for c in '/\\:*?"<>|') or name.rstrip(" .") != name:
            raise IntakeError("INPUT_REJECTED", "Supply a filename without a path.", 422)
        extension = Path(name).suffix.lower().lstrip(".")
        if extension not in self.settings.media.allowed_extensions:
            raise IntakeError("INPUT_REJECTED", "This video extension is unsupported.", 415)
        return extension

    def bounded_size(self, size: int):
        if size > self.maximum:
            raise IntakeError("UPLOAD_TOO_LARGE", "The video exceeds the configured size limit.", 413)

    def import_path(self, value: str) -> Path:
        path = Path(value)
        if ".." in path.parts or not local_absolute(path):
            raise IntakeError("IMPORT_PATH_NOT_ALLOWED", "The file must be in an allowed import directory.", 403)
        try:
            resolved = path.resolve(strict=True)
            if not local_absolute(resolved) or not any(resolved.is_relative_to(root) for root in self.roots):
                raise IntakeError("IMPORT_PATH_NOT_ALLOWED", "The file must be in an allowed import directory.", 403)
            if not stat.S_ISREG(resolved.stat().st_mode):
                raise IntakeError("INPUT_REJECTED", "Select a readable video file.", 422)
            return resolved
        except (OSError, ValueError, RuntimeError) as exc:
            raise IntakeError("INPUT_REJECTED", "Select a readable video file.", 422) from exc

    def filesystem_error(self, exc: OSError) -> IntakeError:
        if exc.errno == 28 or getattr(exc, "winerror", None) in (39, 112):
            return IntakeError(
                "INSUFFICIENT_DISK_SPACE", "The data volume ran out of space.", 507,
            )
        return IntakeError("STORAGE_ERROR", "The filesystem operation could not be completed.", 500)

    def retry(self, operation):
        attempts = self.settings.storage.replace_retry_attempts
        for index in range(attempts):
            try:
                return operation()
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or index + 1 == attempts:
                    raise
                time.sleep(self.settings.storage.replace_retry_delay_ms / 1000)

    def reconcile(self, known_paths: set[str]):
        for file in self.tmp.glob("upload-*.part"):
            LOG.warning("staged_source_needs_reconciliation", extra={"fields": {"artifact": file.name}})
        observed = {p.relative_to(self.root).as_posix() for p in self.sources.glob("*/original.*")}
        for name in sorted(known_paths ^ observed):
            LOG.warning("source_record_file_mismatch", extra={"fields": {"artifact": name}})


class StagedSource:
    def __init__(self, storage: Storage, name: str, expected: int | None = None):
        self.storage = storage
        self.name = name
        self.extension = storage.filename(name)
        if expected is not None:
            storage.bounded_size(expected)
        storage.preflight(expected or 0)
        self.stream = tempfile.NamedTemporaryFile(
            mode="wb", dir=storage.tmp, prefix="upload-", suffix=".part", delete=False,
        )
        self.path = Path(self.stream.name)
        self.digest = hashlib.sha256()
        self.size = 0
        self.retain = False

    def append(self, chunk: bytes):
        self.storage.bounded_size(self.size + len(chunk))
        self.storage.preflight(len(chunk))
        self.stream.write(chunk)
        self.digest.update(chunk)
        self.size += len(chunk)

    def finish(self):
        if self.stream.closed:
            return
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.stream.close()
        if self.size == 0:
            raise IntakeError("INVALID_MEDIA", "The video is empty.", 422)

    def cleanup(self):
        try:
            self.stream.close()
            if not self.retain:
                self.storage.retry(lambda: self.path.unlink(missing_ok=True))
        except OSError:
            LOG.error("source_staging_cleanup_failed", extra={"fields": {"artifact": self.path.name}})


@contextmanager
def stage_source(storage: Storage, name: str, expected: int | None = None):
    stage = StagedSource(storage, name, expected)
    try:
        yield stage
    finally:
        stage.cleanup()


def verify_ffprobe(executable: Path):
    message = "FFprobe is unavailable. Set CLIPPINGS_FFPROBE_PATH to a usable local FFprobe executable."
    try:
        if not local_absolute(executable) or not executable.is_file():
            raise RuntimeError(message)
        version = subprocess.run([str(executable), "-version"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(message) from exc
    if version.returncode or not version.stdout.startswith(b"ffprobe version "):
        raise RuntimeError(message)


def probe(stage: StagedSource) -> dict:
    settings = stage.storage.settings.media
    command = probe_command(settings.ffprobe_path, stage.path, stage.extension)
    try:
        result = subprocess.run(command, capture_output=True, timeout=settings.probe_timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        raise IntakeError("MEDIA_VALIDATION_TIMEOUT", "FFprobe timed out validating the video.", 422) from exc
    except OSError as exc:
        raise IntakeError("MEDIA_TOOL_UNAVAILABLE", "The configured FFprobe executable could not start.", 503) from exc
    if result.returncode != 0:
        raise IntakeError("INVALID_MEDIA", "FFprobe could not validate a video stream and duration.", 422)
    return parse_probe(result.stdout)


def probe_command(executable, path, extension):
    return [
        str(executable), "-v", "error", "-protocol_whitelist", "file",
        "-format_whitelist", FORMATS[extension], "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate:stream_disposition=attached_pic",
        "-of", "json", str(path),
    ]


def parse_probe(output):
    try:
        metadata = json.loads(output)
        video = next(
            s for s in metadata["streams"]
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        )
        audio = next((s for s in metadata["streams"] if s["codec_type"] == "audio"), None)
        duration = float(metadata["format"]["duration"])
        width, height = int(video["width"]), int(video["height"])
        if not math.isfinite(duration) or min(duration, width, height) <= 0:
            raise ValueError
    except (ValueError, TypeError, KeyError, StopIteration) as exc:
        raise IntakeError("INVALID_MEDIA", "FFprobe could not validate a video stream and duration.", 422) from exc
    try:
        frame_rate = float(Fraction(video.get("avg_frame_rate", "0")))
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        frame_rate = 0
    return {
        "duration_seconds": duration, "width": width, "height": height,
        "has_video": True, "has_audio": audio is not None,
        "frame_rate": frame_rate if math.isfinite(frame_rate) and frame_rate > 0 else None,
        "video_codec": video.get("codec_name", "unknown"),
        "audio_codec": audio.get("codec_name") if audio else None,
    }


def copy_import(stage: StagedSource, resolved: Path, requested: str):
    if stage.storage.import_path(requested) != resolved:
        raise IntakeError("IMPORT_PATH_NOT_ALLOWED", "The source path changed during registration.", 403)
    try:
        with resolved.open("rb") as handle:
            initial = os.fstat(handle.fileno())
            if not stat.S_ISREG(initial.st_mode) or not same_open_file(handle, resolved):
                raise IntakeError("IMPORT_PATH_NOT_ALLOWED", "The source path changed during registration.", 403)
            stage.storage.bounded_size(initial.st_size)
            stage.storage.preflight(initial.st_size)
            for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
                stage.append(chunk)
            final = os.fstat(handle.fileno())
            if stage.size != initial.st_size or final.st_mtime_ns != initial.st_mtime_ns:
                raise IntakeError("INPUT_REJECTED", "The source changed while being copied.", 422)
    except (FileNotFoundError, PermissionError) as exc:
        raise IntakeError("INPUT_REJECTED", "The source could not be read.", 422) from exc


def prepare_source_publication(db, stage: StagedSource, category: str, source_type: str, reference: str | None,
                               metadata: dict | None = None):
    stage.finish()
    values = {"sha256": stage.digest.hexdigest()}
    lookup = text("SELECT * FROM sources WHERE sha256 = :sha256")
    with db.read() as session:
        found = session.execute(lookup, values).mappings().first()
    if found:
        existing = stage.storage.root / found["stored_path"]
        if not existing.is_file() or not existing.resolve().is_relative_to(stage.storage.sources):
            raise IntakeError("STORAGE_ERROR", "An existing source needs storage reconciliation.", 500)
        return dict(found), False, None

    values.update(metadata if metadata is not None else probe(stage))
    values.update(id=str(uuid4()), original_name=stage.name, source_type=source_type,
                  source_reference=reference, size_bytes=stage.size, category=category,
                  status="READY", created_at=datetime.now(UTC).isoformat())
    final = stage.storage.sources / values["id"] / f"original.{stage.extension}"
    values["stored_path"] = final.relative_to(stage.storage.root).as_posix()
    return values, True, final


def publish_source_files(storage: Storage, stage: StagedSource, values: dict, final: Path):
    final.parent.mkdir()
    stage.retain = True
    try:
        storage.retry(lambda: os.replace(stage.path, final))
        with final.open("rb") as handle:
            match = hashlib.file_digest(handle, "sha256").hexdigest() == values["sha256"]
        if not match:
            raise IntakeError("STORAGE_ERROR", "The published file failed its integrity check.", 500)
        sidecar = final.with_name("source.json")
        with sidecar.with_suffix(".tmp").open("x", encoding="utf-8") as handle:
            json.dump({key: value for key, value in values.items() if key != "source_reference"}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        storage.retry(lambda: os.replace(sidecar.with_suffix(".tmp"), sidecar))
    except (OSError, IntakeError):
        LOG.error("source_publication_failed", extra={"fields": {"artifact": values["stored_path"], "stage": stage.path.name}})
        raise
    return sidecar


def insert_or_reuse_source_row(session, values: dict) -> tuple[dict, bool]:
    columns = ", ".join(values)
    bindings = ", ".join(f":{key}" for key in values)
    lookup = text("SELECT * FROM sources WHERE sha256 = :sha256")
    result = session.execute(
        text(f"INSERT INTO sources ({columns}) VALUES ({bindings}) ON CONFLICT(sha256) DO NOTHING"),
        values,
    )
    inserted = result.rowcount == 1
    winner = dict(session.execute(lookup, {"sha256": values["sha256"]}).mappings().one())
    return winner, inserted


def cleanup_unused_source_files(storage: Storage, final: Path, sidecar: Path):
    try:
        storage.retry(final.unlink)
        storage.retry(sidecar.unlink)
        storage.retry(final.parent.rmdir)
    except OSError:
        LOG.warning("duplicate_cleanup_failed", extra={"fields": {"artifact": final.relative_to(storage.root).as_posix()}})


def register(db, stage: StagedSource, category: str, source_type: str, reference: str | None,
             metadata: dict | None = None):
    values, needs_publish, final = prepare_source_publication(
        db, stage, category, source_type, reference, metadata=metadata,
    )
    if not needs_publish:
        return values, False

    sidecar = publish_source_files(stage.storage, stage, values, final)
    try:
        with db.write.begin() as session:
            winner, inserted = insert_or_reuse_source_row(session, values)
    except SQLAlchemyError as exc:
        LOG.error("source_persistence_failed", extra={"fields": {"artifact": values["stored_path"]}})
        raise IntakeError("DATABASE_ERROR", "The source was retained for reconciliation.", 503) from exc
    if not inserted:
        cleanup_unused_source_files(stage.storage, final, sidecar)
    LOG.info("source_registered" if inserted else "source_reused", extra={"fields": {"source_id": winner["id"]}})
    return winner, inserted
