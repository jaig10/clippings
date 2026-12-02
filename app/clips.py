from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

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


class ClipValidation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    aspect_ratio: str
    orientation: Literal["portrait", "landscape", "square"]
    ffprobe_exit_code: int = Field(ge=0, le=0)
    full_decode_exit_code: int = Field(ge=0, le=0)
    warnings: list[str]


class PublicationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    id: str
    source_id: str = Field(min_length=1)
    job_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    engine_key: str = Field(min_length=1)
    file_path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0, le=2**63 - 1)
    source_start_seconds: float | None = Field(ge=0)
    source_end_seconds: float | None = Field(ge=0)
    duration_seconds: float = Field(gt=0)
    width: int = Field(gt=0, le=2**63 - 1)
    height: int = Field(gt=0, le=2**63 - 1)
    fps: float | None = Field(gt=0)
    video_codec: str = Field(min_length=1)
    audio_codec: str | None
    has_audio: bool
    title: str | None
    description: str | None
    transcript_text: str | None
    validation_status: Literal["VALID", "VALID_WITH_WARNINGS"]
    validation_json: str
    raw_output_reference: str | None
    created_at: str


def unique_json_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate_receipt_fields")
    return fields


def read_publication_receipt(root, path):
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("redirected_receipt")
    receipt = PublicationReceipt.model_validate(json.loads(path.read_bytes(), object_pairs_hook=unique_json_fields))
    if str(UUID(receipt.id)) != receipt.id or path.name != f"{receipt.id}.publication.json":
        raise ValueError("receipt_identity_mismatch")
    workspace_job, _, workspace_execution, _ = path.relative_to(root / "jobs").parts[:-1]
    if (receipt.job_id, receipt.execution_id) != (workspace_job, workspace_execution):
        raise ValueError("receipt_workspace_mismatch")

    extension = receipt.file_path.rsplit(".", 1)[-1]
    relative_path = f"clips/{receipt.id}.{extension}"
    if extension not in FORMATS or receipt.file_path != relative_path:
        raise ValueError("final_path_mismatch")

    validation = ClipValidation.model_validate(json.loads(receipt.validation_json, object_pairs_hook=unique_json_fields))
    orientation, aspect_ratio = clip_geometry(receipt.width, receipt.height)
    if (validation.orientation, validation.aspect_ratio) != (orientation, aspect_ratio):
        raise ValueError("validation_geometry_mismatch")
    if receipt.validation_status != ("VALID_WITH_WARNINGS" if validation.warnings else "VALID"):
        raise ValueError("validation_status_mismatch")
    start, end = receipt.source_start_seconds, receipt.source_end_seconds
    if start is not None and end is not None and end < start:
        raise ValueError("invalid_source_offsets")
    if datetime.fromisoformat(receipt.created_at).tzinfo is None:
        raise ValueError("invalid_created_at")
    return receipt.model_dump(), root / relative_path


def verify_publication(root, path, values, token):
    path = confined_file(root / "clips", path)
    return path.stat().st_size == values["size_bytes"] and digest_file(path, token) == values["sha256"]


def clip_geometry(width, height):
    divider = math.gcd(width, height)
    orientation = "portrait" if width < height else "landscape" if width > height else "square"
    return orientation, f"{width // divider}:{height // divider}"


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
    orientation, aspect_ratio = clip_geometry(width, height)
    validation = {
        "orientation": orientation, "aspect_ratio": aspect_ratio,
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
    if not verify_publication(storage.root, destination, values, token):
        raise IntakeError("INVALID_OUTPUT", "The published clip failed its integrity check.", 422)
    return values
