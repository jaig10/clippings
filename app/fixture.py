"""Controlled media fixture for Phase B verification."""

from .clips import Artifact, confined_file, digest_file
from .diagnostics import IntakeError
from .intake import FORMATS
from .jobs import json_value


def produce_fixture(source, raw, storage, snapshot, run, token):
    try:
        origin = confined_file(storage.sources, storage.root / source["stored_path"])
    except (IntakeError, OSError) as exc:
        raise IntakeError("INPUT_REJECTED", "The managed source is unavailable.", 422) from exc
    if digest_file(origin, token) != snapshot["source_sha256"]:
        raise IntakeError("INPUT_REJECTED", "The managed source no longer matches its recorded hash.", 422)
    extension = origin.suffix.lower().lstrip(".")
    if extension not in FORMATS:
        raise IntakeError("INPUT_REJECTED", "The fixture does not support this source format.", 422)
    output = raw / f"fixture.{extension}"
    command = [snapshot["ffmpeg_path"], "-nostdin", "-v", "error", "-n"]
    if snapshot["fixture_realtime"]:
        command.append("-re")
    command.extend([
        "-protocol_whitelist", "file", "-format_whitelist", FORMATS[extension], "-i", str(origin),
        "-map", "0:V:0", "-map", "0:a?", "-t", "12", "-c", "copy", str(output),
    ])
    code, _ = run(command, "fixture", snapshot["fixture_timeout_seconds"])
    manifest = raw / "fixture.json"
    manifest.write_text(json_value({
        "profile": "controlled-fixture-1", "original_sha256": snapshot["source_sha256"],
        "exit_code": code, "artifact": output.name if output.is_file() else None,
    }) + "\n", encoding="utf-8")
    return code, Artifact(output, output.relative_to(storage.root).as_posix(), "Controlled fixture")
