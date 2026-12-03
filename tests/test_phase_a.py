import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from starlette.requests import ClientDisconnect, Request

from app import intake
from app.main import create_app
from app.settings import Settings


@pytest.fixture
def settings(tmp_path):
    imports = tmp_path / "imports"
    imports.mkdir()
    return Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"allowed_import_roots": [imports], "minimum_free_space_gib": 0},
        "uploads": {"max_upload_bytes": 1000000},
        "media": {"ffprobe_path": os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe") or tmp_path / "ffprobe.exe"},
    })


@pytest.fixture
def media(settings):
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    ffprobe = shutil.which(str(settings.media.ffprobe_path))
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFMPEG and CLIPPINGS_TEST_FFPROBE for real media tests.")
    root = settings.storage.allowed_import_roots[0]
    for color in ("red", "blue"):
        subprocess.run([
            ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            f"color={color}:size=64x48:rate=10:duration=1",
            "-c:v", "mpeg4", str(root / f"{color}.mp4"),
        ], check=True)
    return root


def make_client(settings):
    if not settings.media.ffprobe_path.is_file():
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE to an absolute FFprobe executable path.")
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8080")


@pytest.mark.parametrize("present", [False, True], ids=["missing", "invalid-executable"])
def test_startup_rejects_unusable_ffprobe(settings, tmp_path, present):
    path = tmp_path / "invalid-ffprobe.exe"
    if present:
        path.write_text("not an executable", encoding="utf-8")
        path.chmod(0o700)
    settings.media.ffprobe_path = path
    with pytest.raises(RuntimeError, match="FFprobe is unavailable"), TestClient(
        create_app(settings), base_url="http://127.0.0.1:8080",
    ):
        pytest.fail("Unusable FFprobe must prevent startup.")
    assert not (settings.app.data_dir / "app.db").exists()


def test_runtime_probe_timeout_remains_typed(settings, media, monkeypatch):
    with make_client(settings) as client:
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
        monkeypatch.setattr(intake.subprocess, "run", timeout)
        response = upload(client, (media / "red.mp4").read_bytes())
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "MEDIA_VALIDATION_TIMEOUT"
        assert not list((settings.app.data_dir / "tmp").iterdir())


def upload(client, contents, name="video.mp4"):
    return client.post("/api/v1/sources/upload", params={"filename": name},
                       content=contents, headers={"Content-Type": "application/octet-stream"})


def test_live_media_intake_and_restart(settings, media):
    root = settings.app.data_dir
    original = (media / "red.mp4").read_bytes()
    with make_client(settings) as client:
        assert "Register a local file" in client.get("/").text
        assert client.get("/assets/sources.js").status_code == 200
        uploaded = upload(client, original)
        assert uploaded.status_code == 201, uploaded.text
        row = uploaded.json()
        assert row["sha256"] == hashlib.sha256(original).hexdigest()
        assert row["has_video"] and not row["has_audio"]
        assert (row["width"], row["height"], row["duration_seconds"]) == (64, 48, 1.0)
        assert row["status"] == "READY"
        registered = client.post("/api/v1/sources/register", json={
            "path": str(media / "blue.mp4"), "category": "educational",
        })
        assert registered.status_code == 201, registered.text
        assert registered.json()["source_type"] == "local_file"
        assert registered.json()["category"] == "educational"
        duplicate = upload(client, original, "alternative.mp4")
        assert duplicate.status_code == 200
        assert duplicate.json()["id"] == row["id"]
        assert client.get("/api/v1/sources/" + row["id"] + "/jobs").json() == []
        assert client.get("/api/v1/sources/" + row["id"]).json() == row
        assert not list((root / "tmp").iterdir())
    with make_client(settings) as restarted:
        assert len(restarted.get("/api/v1/sources").json()) == 2
        assert restarted.get("/api/v1/health").json()["schema_version"] == 5
    final = root / "sources" / row["id"]
    assert (final / "original.mp4").read_bytes() == original
    assert json.loads((final / "source.json").read_text())["sha256"] == row["sha256"]
    connection = sqlite3.connect(root / "app.db")
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert connection.execute("SELECT count(*) FROM sources").fetchone() == (2,)
        assert {name for name, in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")} == {
            "sources", "processing_jobs", "engine_executions", "clips", "runner_lease", "source_ingestions",
            "blind_review_sessions", "blind_review_items", "evaluations", "candidate_groups",
            "candidate_group_members", "candidate_group_projection",
        }
    finally:
        connection.close()


def test_sqlite_serializes_writers_and_allows_snapshot_reads(settings):
    with make_client(settings) as client:
        db = client.app.state.db
        with db.write_engine.begin() as write:
            assert write.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            with db.read_engine.begin() as reader:
                assert reader.exec_driver_sql("SELECT count(*) FROM sources").scalar_one() == 0
            with db.write_engine.connect() as contender:
                with pytest.raises(OperationalError, match="database is locked"):
                    contender.begin()


def test_limits_and_invalid_media(settings):
    settings.uploads.max_upload_bytes = 64
    with make_client(settings) as client:
        assert upload(client, b"a" * 65).status_code == 413
        assert upload(client, iter([b"a" * 60, b"b" * 5])).status_code == 413
        assert upload(client, b"bad", "../test.mp4").status_code == 422
        assert upload(client, b"bad", "test.txt").status_code == 415
        rejected = upload(client, b"")
        assert rejected.status_code == 422
        assert client.get("/api/v1/sources").json() == []
        assert not list((settings.app.data_dir / "tmp").iterdir())


def test_invalid_media_real_probe(settings, media):
    with make_client(settings) as client:
        rejected = upload(client, b"not video")
        assert rejected.status_code == 422
        assert rejected.json()["error"]["code"] == "INVALID_MEDIA"
        assert not list((settings.app.data_dir / "tmp").iterdir())


def test_outside_root_traversal_and_cross_origin(settings, tmp_path):
    outside = tmp_path / "outside.mp4"
    outside.touch()
    inside = settings.storage.allowed_import_roots[0]
    with make_client(settings) as client:
        for path in (outside, inside / ".." / "outside.mp4", Path(r"\\server\share\video.mp4")):
            denied = client.post("/api/v1/sources/register", json={"path": str(path)})
            assert denied.status_code == 403
        denied = client.post("/api/v1/sources/register", json={"path": str(outside)},
                             headers={"Origin": "https://elsewhere.example"})
        assert denied.status_code == 403
        assert "/api/v1/sources/youtube" in client.app.openapi()["paths"]
        assert client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"},
                           headers={"Origin": "https://elsewhere.example"}).status_code == 403


def test_disk_preflight_and_write_failure_are_typed(settings, monkeypatch):
    with make_client(settings) as client:
        with monkeypatch.context() as patch:
            patch.setattr(intake.shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(100, 100, 0))
            result = upload(client, b"video")
            assert result.status_code == 507
            assert result.json()["error"]["code"] == "INSUFFICIENT_DISK_SPACE"
        with monkeypatch.context() as patch:
            def fail(*args, **kwargs):
                raise OSError(28, "full")
            patch.setattr(intake.StagedSource, "append", fail)
            result = upload(client, b"video")
            assert result.status_code == 507
        assert not list((settings.app.data_dir / "tmp").iterdir())


def test_interrupted_stream_removes_partial_file(settings, monkeypatch):
    async def interrupted(_self):
        yield b"partial"
        raise ClientDisconnect

    monkeypatch.setattr(Request, "stream", interrupted)
    with make_client(settings) as client:
        response = upload(client, b"video")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "UPLOAD_INTERRUPTED"
        assert not list((settings.app.data_dir / "tmp").iterdir())


def test_replace_failure_preserves_staged_source(settings, media, monkeypatch):
    def fail(*args, **kwargs):
        raise PermissionError("publication failure")

    original = (media / "red.mp4").read_bytes()
    monkeypatch.setattr(intake.os, "replace", fail)
    with make_client(settings) as client:
        response = upload(client, original)
        assert response.status_code == 500
        assert client.get("/api/v1/sources").json() == []
        staged = list((settings.app.data_dir / "tmp").glob("upload-*.part"))
        assert len(staged) == 1 and staged[0].read_bytes() == original


def test_concurrent_uploads_register_one_source(settings, media, monkeypatch):
    original = (media / "red.mp4").read_bytes()
    real_probe = intake.probe
    barrier = threading.Barrier(2, timeout=10)

    def synced_probe(stage):
        result = real_probe(stage)
        barrier.wait()
        return result

    monkeypatch.setattr(intake, "probe", synced_probe)
    with make_client(settings) as client, ThreadPoolExecutor(max_workers=2) as threads:
        results = list(threads.map(lambda name: upload(client, original, name), ["first.mp4", "second.mp4"]))
        assert sorted(response.status_code for response in results) == [200, 201]
        assert len({response.json()["id"] for response in results}) == 1
        assert len(list((settings.app.data_dir / "sources").iterdir())) == 1
