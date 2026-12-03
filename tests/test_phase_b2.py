from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from queue import SimpleQueue
import shutil
import sqlite3
import subprocess
import sys
from threading import Event, Thread
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import Database
from app.intake import Storage
from app.jobs import row
from app.main import create_app
from app.processes import prior_process_alive
from app.runner import Runner
from app.settings import Settings
from app.youtube import parse_youtube_url, verify_yt_dlp


def make_fake_yt_dlp(tmp_path: Path, script_body: str) -> Path:
    script = tmp_path / "fake_yt_dlp.py"
    script.write_text(script_body, encoding="utf-8")
    if os.name == "nt":
        wrapper = tmp_path / "yt-dlp.cmd"
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="ascii")
        return wrapper
    wrapper = tmp_path / "yt-dlp"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    return wrapper


def generate_mp4(ffmpeg_path: Path, target: Path, duration: int = 1):
    subprocess.run(
        [
            str(ffmpeg_path), "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=blue:size=80x48:rate=10:duration={duration}",
            "-c:v", "mpeg4", "-y", str(target),
        ],
        check=True,
    )


def poll(predicate, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        outcome = predicate()
        if outcome:
            return outcome
        time.sleep(0.05)
    pytest.fail("Timed out waiting for condition.")


@contextmanager
def running(settings):
    storage = Storage(settings)
    db = Database(storage.root / "app.db")
    db.migrate()
    stop = Event()
    errors = SimpleQueue()

    def boot():
        try:
            Runner(db, storage, stop).run()
        except Exception as exc:
            errors.put(exc)

    thread = Thread(target=boot)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=20)
        assert not thread.is_alive()
        db.close()
        if not errors.empty():
            raise errors.get()


def wait_ingestion_terminal(client, ingestion_id):
    def terminal():
        value = client.get(f"/api/v1/source-ingestions/{ingestion_id}").json()
        return value if value["finished_at"] else None
    return poll(terminal)


@pytest.fixture
def b2_env(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG for Phase B2 tests.")

    sample = tmp_path / "sample_yt.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    yt_dlp = make_fake_yt_dlp(tmp_path, f"""
import shutil, sys
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("2026.11.23")
    raise SystemExit(0)
out_tpl = Path(sys.argv[sys.argv.index("-o") + 1])
out_tpl.parent.mkdir(parents=True, exist_ok=True)
video_url = sys.argv[-1]
vid = video_url.split("v=")[-1]
dest = out_tpl.parent / f"{{vid}}.mp4"
shutil.copyfile(r"{sample}", dest)
print(f"[download] Destination: {{dest}}")
""")
    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe, "yt_dlp_path": yt_dlp},
        "runtime": {
            "fixture_enabled": True, "fixture_realtime": False, "poll_seconds": 0.05,
            "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1,
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        yield client, settings, sample, tmp_path


def test_migrates_existing_phase_b_database_preserving_foreign_keys(tmp_path):
    db_path = tmp_path / "app.db"
    m1 = (Path(__file__).parents[1] / "app/migrations/001_sources.sql").read_text()
    m2 = (Path(__file__).parents[1] / "app/migrations/002_processing.sql").read_text()
    conn = sqlite3.connect(db_path)
    with conn:
        conn.executescript(m1 + "\n" + m2 + "\nPRAGMA user_version=2;")
        conn.execute("""
            INSERT INTO sources (id,original_name,source_type,stored_path,sha256,size_bytes,duration_seconds,
                width,height,has_video,has_audio,video_codec,category,status,created_at)
            VALUES ('s1','v.mp4','upload','sources/s1/original.mp4',?,100,1,80,48,1,0,'mpeg4','unknown','READY','2026-12-03')
        """, ("a" * 64,))
        conn.execute("""
            INSERT INTO processing_jobs (id,source_id,mode,status,category_snapshot,requested_engines_json,
                fallback_order_json,created_at,request_fingerprint,request_snapshot_json)
            VALUES ('j1','s1','single','QUEUED','unknown','["fixture"]','[]','2026-12-03','fp','{}')
        """)
    conn.close()

    db = Database(db_path)
    try:
        db.migrate()
        db.migrate()
        with db.read() as session:
            assert session.execute(text("PRAGMA user_version")).scalar_one() == 5
            assert row(session, "SELECT id FROM processing_jobs WHERE id='j1'")["id"] == "j1"
        with db.write.begin() as session:
            session.execute(text("""
                INSERT INTO sources (id,original_name,source_type,stored_path,sha256,size_bytes,duration_seconds,
                    width,height,has_video,has_audio,video_codec,category,status,created_at)
                VALUES ('s2','yt.mp4','youtube_download','sources/s2/original.mp4',:h,100,1,80,48,1,0,'mpeg4','unknown','READY','2026-12-03')
            """), {"h": "b" * 64})
            assert session.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
        with pytest.raises(IntegrityError):
            with db.write.begin() as session:
                session.execute(text("""
                    INSERT INTO sources (id,original_name,source_type,stored_path,sha256,size_bytes,duration_seconds,
                        width,height,has_video,has_audio,video_codec,category,status,created_at)
                    VALUES ('s3','old.mp4','youtube','sources/s3/original.mp4',:h,100,1,80,48,1,0,'mpeg4','unknown','READY','2026-12-03')
                """), {"h": "c" * 64})
    finally:
        db.close()


def test_upgrades_existing_v3_database_with_old_youtube_constraint_to_v4(tmp_path):
    db_path = tmp_path / "app.db"
    migrations_dir = Path(__file__).parents[1] / "app/migrations"
    m1 = (migrations_dir / "001_sources.sql").read_text(encoding="utf-8")
    m2 = (migrations_dir / "002_processing.sql").read_text(encoding="utf-8")
    m3 = (migrations_dir / "003_source_ingestions.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(db_path)
    with conn:
        conn.executescript(m1 + "\n" + m2 + "\n" + m3 + "\nPRAGMA user_version=3;")
        conn.execute("""
            INSERT INTO sources (id,original_name,source_type,source_reference,stored_path,sha256,size_bytes,
                duration_seconds,width,height,has_video,has_audio,video_codec,category,status,created_at)
            VALUES
                ('u1','up.mp4','upload',NULL,'sources/u1/original.mp4',?,100,1,80,48,1,0,'mpeg4','podcast','READY','2026-12-03'),
                ('l1','loc.mp4','local_file','D:/clip/loc.mp4','sources/l1/original.mp4',?,200,2,80,48,1,1,'h264','gaming','READY','2026-12-03'),
                ('y1','old_yt.mp4','youtube','https://www.youtube.com/watch?v=dQw4w9WgXcQ','sources/y1/original.mp4',?,300,3,80,48,1,1,'h264','educational','READY','2026-12-03')
        """, ("1" * 64, "2" * 64, "3" * 64))
        conn.execute("""
            INSERT INTO processing_jobs (id,source_id,mode,status,category_snapshot,requested_engines_json,
                fallback_order_json,created_at,request_fingerprint,request_snapshot_json)
            VALUES ('j_v3','y1','single','QUEUED','educational','["fixture"]','[]','2026-12-03','fp_v3','{}')
        """)
        conn.execute("""
            INSERT INTO source_ingestions (id,status,source_url,youtube_video_id,category,source_id,created_at,
                finished_at,request_fingerprint)
            VALUES ('ing_v3','SUCCEEDED','https://www.youtube.com/watch?v=dQw4w9WgXcQ','dQw4w9WgXcQ',
                'educational','y1','2026-12-03','2026-12-03','fp_ing_v3')
        """)
    conn.close()

    db = Database(db_path)
    try:
        db.migrate()
        db.migrate()
        with db.read() as session:
            assert session.execute(text("PRAGMA user_version")).scalar_one() == 5
            assert session.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert session.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            idx = session.execute(text(
                "SELECT name FROM sqlite_master WHERE type='index' AND name='ix_sources_created_at'"
            )).scalar_one()
            assert idx == "ix_sources_created_at"
            u1 = row(session, "SELECT * FROM sources WHERE id='u1'")
            l1 = row(session, "SELECT * FROM sources WHERE id='l1'")
            y1 = row(session, "SELECT * FROM sources WHERE id='y1'")
            assert u1["source_type"] == "upload" and u1["original_name"] == "up.mp4"
            assert l1["source_type"] == "local_file" and l1["source_reference"] == "D:/clip/loc.mp4"
            assert y1["source_type"] == "youtube_download"
            assert y1["source_reference"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            assert row(session, "SELECT source_id FROM processing_jobs WHERE id='j_v3'")["source_id"] == "y1"
            assert row(session, "SELECT source_id FROM source_ingestions WHERE id='ing_v3'")["source_id"] == "y1"

        with db.write.begin() as session:
            session.execute(text("""
                INSERT INTO sources (id,original_name,source_type,source_reference,stored_path,sha256,size_bytes,
                    duration_seconds,width,height,has_video,has_audio,video_codec,category,status,created_at)
                VALUES ('y2','new_yt.mp4','youtube_download','https://www.youtube.com/watch?v=9bZkp7q19f0',
                    'sources/y2/original.mp4',:h,400,4,80,48,1,1,'h264','educational','READY','2026-12-03')
            """), {"h": "4" * 64})
            assert row(session, "SELECT source_type FROM sources WHERE id='y2'")["source_type"] == "youtube_download"

        with pytest.raises(IntegrityError):
            with db.write.begin() as session:
                session.execute(text("""
                    INSERT INTO sources (id,original_name,source_type,stored_path,sha256,size_bytes,
                        duration_seconds,width,height,has_video,has_audio,video_codec,category,status,created_at)
                    VALUES ('y_bad','bad.mp4','youtube','sources/y_bad/original.mp4',:h,100,1,80,48,1,0,'mpeg4','unknown','READY','2026-12-03')
                """), {"h": "5" * 64})
    finally:
        db.close()


def test_youtube_url_validation_and_canonicalization():
    assert parse_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s") == (
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"
    )
    assert parse_youtube_url("https://youtu.be/dQw4w9WgXcQ?si=share123") == (
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"
    )
    assert parse_youtube_url("https://youtube.com/shorts/abcDEF_1234") == (
        "https://www.youtube.com/watch?v=abcDEF_1234", "abcDEF_1234"
    )
    assert parse_youtube_url("https://m.youtube.com/live/abcDEF_1234") == (
        "https://www.youtube.com/watch?v=abcDEF_1234", "abcDEF_1234"
    )
    for bad in [
        "http://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "file:///C:/video.mp4",
        "https://evil.example/watch?v=dQw4w9WgXcQ",
        "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/playlist?list=PL12345",
        "https://www.youtube.com/watch?v=too_short",
        "https://www.youtube.com:8443/watch?v=dQw4w9WgXcQ",
    ]:
        with pytest.raises(Exception):
            parse_youtube_url(bad)


def test_youtube_ingestion_queue_idempotency_and_dedup(b2_env):
    client, settings, sample, _ = b2_env
    expected_sha = hashlib.sha256(sample.read_bytes()).hexdigest()

    queued = client.post(
        "/api/v1/sources/youtube",
        json={"url": "https://youtu.be/dQw4w9WgXcQ?si=abc", "category": "educational"},
        headers={"Idempotency-Key": "yt-k1"},
    )
    assert queued.status_code == 202, queued.text
    first = queued.json()
    assert first["status"] == "QUEUED"
    assert first["youtube_video_id"] == "dQw4w9WgXcQ"
    assert first["source_url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    # Idempotent replay
    replay = client.post(
        "/api/v1/sources/youtube",
        json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "category": "educational"},
        headers={"Idempotency-Key": "yt-k1"},
    )
    assert replay.status_code == 202 and replay.json()["id"] == first["id"]

    # Idempotency conflict
    conflict = client.post(
        "/api/v1/sources/youtube",
        json={"url": "https://youtu.be/9bZkp7q19f0"},
        headers={"Idempotency-Key": "yt-k1"},
    )
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # Active duplicate protection across alternate YouTube URL form
    dup = client.post("/api/v1/sources/youtube", json={"url": "https://www.youtube.com/shorts/dQw4w9WgXcQ"})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "ACTIVE_INGESTION_EXISTS"

    with running(settings):
        done = wait_ingestion_terminal(client, first["id"])
    assert done["status"] == "SUCCEEDED", done
    assert done["source_id"] is not None

    src = client.get(f"/api/v1/sources/{done['source_id']}").json()
    assert src["source_type"] == "youtube_download" and src["sha256"] == expected_sha
    assert (settings.app.data_dir / "sources" / src["id"] / "original.mp4").is_file()
    sidecar = json.loads((settings.app.data_dir / "sources" / src["id"] / "source.json").read_text(encoding="utf-8"))
    assert sidecar["source_type"] == "youtube_download"
    ingest_dir = settings.app.data_dir / "ingestions" / first["id"]
    assert (ingest_dir / "logs/processes.jsonl").is_file()
    assert not (ingest_dir / "tmp").exists()

    # Second YouTube URL producing byte-identical media reuses the existing SHA-256 source
    second = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/9bZkp7q19f0"}).json()
    with running(settings):
        done2 = wait_ingestion_terminal(client, second["id"])
    assert done2["status"] == "SUCCEEDED"
    assert done2["source_id"] == src["id"]
    assert len(client.get("/api/v1/sources").json()) == 1


def test_youtube_ingestion_and_job_share_single_runner_sequentially(b2_env):
    client, settings, sample, tmp_path = b2_env
    source_id = client.post(
        "/api/v1/sources/upload?filename=local.mp4",
        content=sample.read_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    ).json()["id"]
    yt = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
    job = client.post("/api/v1/jobs", json={"source_id": source_id, "mode": "single", "engines": ["fixture"]}).json()

    with running(settings):
        yt_done = wait_ingestion_terminal(client, yt["id"])
        job_done = poll(lambda: (v := client.get(f"/api/v1/jobs/{job['id']}").json()) and v["finished_at"] and v)
    assert yt_done["status"] == "SUCCEEDED"
    assert job_done["status"] == "SUCCEEDED"
    # Verify non-overlapping execution timestamps (ingestion ran first under FIFO)
    assert yt_done["finished_at"] <= job_done["started_at"]


def test_youtube_ingestion_cancellation_and_cleanup(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    yt_dlp = make_fake_yt_dlp(tmp_path, """
import sys, time
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("2026.11.23")
    raise SystemExit(0)
out_tpl = Path(sys.argv[sys.argv.index("-o") + 1])
out_tpl.parent.mkdir(parents=True, exist_ok=True)
(out_tpl.parent / "partial.mp4.part").write_bytes(b"partial")
print("downloading...", flush=True)
time.sleep(30)
""")
    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe, "yt_dlp_path": yt_dlp},
        "runtime": {
            "poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2,
            "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1,
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        # Cancel while still QUEUED
        q_only = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/queued12345"}).json()
        client.post(f"/api/v1/source-ingestions/{q_only['id']}/cancel")
        # Active download cancelled mid-flight
        active = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/active12345"}).json()
        logs = settings.app.data_dir / "ingestions" / active["id"] / "logs" / "processes.jsonl"
        with running(settings):
            q_done = wait_ingestion_terminal(client, q_only["id"])
            assert q_done["status"] == "CANCELLED"
            poll(logs.is_file)
            started = poll(lambda: next((json.loads(line) for line in logs.read_text().splitlines()
                                         if '"event": "started"' in line), None))
            res = client.post(f"/api/v1/source-ingestions/{active['id']}/cancel")
            assert res.status_code == 202 and res.json()["cancel_requested_at"]
            a_done = wait_ingestion_terminal(client, active["id"])
        assert a_done["status"] == "CANCELLED" and a_done["cancelled_at"]
        assert not prior_process_alive(started["actual_pid"], started["creation"])
        events = [json.loads(line) for line in logs.read_text().splitlines()]
        assert events[-1]["event"] == "cleaned" and events[-1]["active_processes"] == 0
        assert not (settings.app.data_dir / "ingestions" / active["id"] / "tmp").exists()


def test_youtube_timeout_sanitized_error_and_restart_recovery(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    sample = tmp_path / "sample.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    yt_dlp = make_fake_yt_dlp(tmp_path, f"""
import shutil, sys, time
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("2026.11.23")
    raise SystemExit(0)
url = sys.argv[-1]
out_tpl = Path(sys.argv[sys.argv.index("-o") + 1])
out_tpl.parent.mkdir(parents=True, exist_ok=True)
if "err12345678" in url:
    print("ERROR: failed to download https://rr1---sn.googlevideo.com/videoplayback?sig=SECRET123", file=sys.stderr)
    raise SystemExit(1)
if "slow1234567" in url:
    time.sleep(15)
vid = url.split("v=")[-1]
shutil.copyfile(r"{sample}", out_tpl.parent / f"{{vid}}.mp4")
""")
    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {
            "ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe,
            "yt_dlp_path": yt_dlp, "yt_dlp_timeout_seconds": 2.0,
        },
        "runtime": {
            "poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2,
            "runner_lease_seconds": 2, "cancellation_poll_seconds": 0.1,
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        err_item = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/err12345678"}).json()
        slow_item = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/slow1234567"}).json()
        with running(settings):
            err_done = wait_ingestion_terminal(client, err_item["id"])
            slow_done = wait_ingestion_terminal(client, slow_item["id"])
        assert err_done["status"] == "FAILED" and err_done["error_code"] == "DOWNLOAD_FAILED"
        assert "googlevideo.com" not in err_done["error_message"]
        assert "<redacted-media-url>" in err_done["error_message"]
        assert slow_done["status"] == "FAILED" and slow_done["error_code"] == "TIMEOUT"

        # Simulated hard crash mid-ingestion -> reconciled INTERRUPTED by replacement Runner
        crash_item = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/slow1234567"}).json()
        settings_file = tmp_path / "crash_b2.json"
        settings_file.write_text(settings.model_dump_json(), encoding="utf-8")
        crash = subprocess.run([sys.executable, "-c", """
import os, sys
from pathlib import Path
from app.database import Database
from app.intake import Storage
from app.queue import Queue
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
Queue.ingestion_paths = lambda *args: os._exit(74)
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)], capture_output=True, text=True, timeout=20)
        assert crash.returncode == 74, crash.stderr
        assert client.get(f"/api/v1/source-ingestions/{crash_item['id']}").json()["status"] == "RUNNING"

        db = client.app.state.db
        def lease_expired():
            with db.read() as session:
                return row(session, "SELECT lease_expires_at FROM runner_lease")["lease_expires_at"] <= time.time()
        poll(lease_expired)
        good_item = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/good1234567"}).json()
        with running(settings):
            recovered = wait_ingestion_terminal(client, crash_item["id"])
            good_done = wait_ingestion_terminal(client, good_item["id"])
        assert recovered["status"] == "INTERRUPTED"
        assert good_done["status"] == "SUCCEEDED" and good_done["source_id"] is not None


def test_unconfigured_yt_dlp_returns_503_and_real_yt_dlp_verifies(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe, "yt_dlp_path": None},
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        res = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
        assert res.status_code == 503 and res.json()["error"]["code"] == "MEDIA_TOOL_UNAVAILABLE"

    real_yt_dlp = Path("D:/ai/phase1-clippings-20261201/open-env/Scripts/yt-dlp.exe")
    if real_yt_dlp.is_file():
        verify_yt_dlp(real_yt_dlp)


def test_p1_crash_after_source_registration_and_dedup_recovery(b2_env, monkeypatch, caplog):
    client, settings, sample, tmp_path = b2_env
    expected_sha = hashlib.sha256(sample.read_bytes()).hexdigest()
    root = settings.app.data_dir
    db = client.app.state.db

    # Case 1: Hard exit after file publication + sources row commit, before ingestion status update
    item1 = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/p1crash0001"}).json()
    settings_file = tmp_path / "p1_crash_settings.json"
    settings_file.write_text(settings.model_dump_json(), encoding="utf-8")
    crash1 = subprocess.run([sys.executable, "-c", """
import os, sys
from pathlib import Path
from app.database import Database
from app.intake import Storage, insert_or_reuse_source_row
from app.queue import Queue
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
def commit_source_then_crash(self, ingestion_id, source_values, is_new_source):
    with self.fenced_ingestion(ingestion_id, reject_cancel=False) as session:
        if is_new_source:
            insert_or_reuse_source_row(session, source_values)
    os._exit(75)
Queue.finalize_ingestion = commit_source_then_crash
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)], capture_output=True, text=True, timeout=25)
    assert crash1.returncode == 75, crash1.stderr
    assert client.get(f"/api/v1/source-ingestions/{item1['id']}").json()["status"] == "RUNNING"
    sources_before = client.get("/api/v1/sources").json()
    assert len(sources_before) == 1 and sources_before[0]["sha256"] == expected_sha
    assert sources_before[0]["source_type"] == "youtube_download"
    source_file = root / "sources" / sources_before[0]["id"] / "original.mp4"
    before_mtime = source_file.stat().st_mtime_ns

    def lease_expired():
        with db.read() as session:
            return row(session, "SELECT lease_expires_at FROM runner_lease")["lease_expires_at"] <= time.time()

    poll(lease_expired)
    with running(settings):
        rec1 = wait_ingestion_terminal(client, item1["id"])
    assert rec1["status"] == "SUCCEEDED" and rec1["source_id"] == sources_before[0]["id"]
    assert source_file.stat().st_mtime_ns == before_mtime
    assert hashlib.sha256(source_file.read_bytes()).hexdigest() == expected_sha

    # Repeated recovery must be idempotent
    with running(settings):
        pass
    assert client.get(f"/api/v1/source-ingestions/{item1['id']}").json() == rec1
    assert len(client.get("/api/v1/sources").json()) == 1

    # Case 2: Crash recovery when source is reused via SHA-256 deduplication
    item2 = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/p1dedup0002"}).json()
    crash2 = subprocess.run([sys.executable, "-c", """
import os, sys
from pathlib import Path
from app.database import Database
from app.intake import Storage
from app.queue import Queue
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
Queue.finalize_ingestion = lambda *args: os._exit(76)
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)], capture_output=True, text=True, timeout=25)
    assert crash2.returncode == 76, crash2.stderr
    poll(lease_expired)
    with running(settings):
        rec2 = wait_ingestion_terminal(client, item2["id"])
    assert rec2["status"] == "SUCCEEDED" and rec2["source_id"] == sources_before[0]["id"]
    assert len(client.get("/api/v1/sources").json()) == 1

    # Case 3: Cancellation arriving at finalization boundary still completes SUCCEEDED with source_id
    item3 = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/p1race00003"}).json()
    from app.queue import Queue as LiveQueue
    orig_finalize = LiveQueue.finalize_ingestion

    def cancel_right_before_finalize(self, ingestion_id, source_values, is_new_source):
        assert client.post(f"/api/v1/source-ingestions/{ingestion_id}/cancel").status_code == 202
        return orig_finalize(self, ingestion_id, source_values, is_new_source)

    monkeypatch.setattr(LiveQueue, "finalize_ingestion", cancel_right_before_finalize)
    with running(settings):
        rec3 = wait_ingestion_terminal(client, item3["id"])
    assert rec3["status"] == "SUCCEEDED" and rec3["source_id"] == sources_before[0]["id"]

    # Case 4: Corrupted receipt is retained and leaves ingestion INTERRUPTED without guessing source_id
    item4 = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/p1badrcpt04"}).json()
    bad_dir = root / "ingestions" / item4["id"]
    bad_dir.mkdir(parents=True, exist_ok=True)
    (bad_dir / "publication.json").write_text("{corrupt", encoding="utf-8")
    with db.write.begin() as session:
        session.execute(text("UPDATE source_ingestions SET status='RUNNING', started_at='2026-12-03' WHERE id=:id"),
                        {"id": item4["id"]})
    caplog.clear()
    with running(settings):
        rec4 = wait_ingestion_terminal(client, item4["id"])
    assert rec4["status"] == "INTERRUPTED" and rec4["source_id"] is None
    assert (bad_dir / "publication.json").read_text(encoding="utf-8") == "{corrupt"
    assert any(rec.message == "ingestion_publication_receipt_retained" for rec in caplog.records)


@pytest.mark.skipif(os.name != "nt", reason="native Windows Job Object child cleanup verification")
def test_p2_hard_kill_runner_terminates_active_yt_dlp_child_and_reconciles(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    sample = tmp_path / "p2_sample.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    yt_dlp = make_fake_yt_dlp(tmp_path, f"""
import shutil, sys, time
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("2026.11.23")
    raise SystemExit(0)
out_tpl = Path(sys.argv[sys.argv.index("-o") + 1])
out_tpl.parent.mkdir(parents=True, exist_ok=True)
url = sys.argv[-1]
if "activekill1" in url:
    (out_tpl.parent / "activekill1.mp4.part").write_bytes(b"partial-bytes")
    print("child_started", flush=True)
    time.sleep(60)
vid = url.split("v=")[-1]
shutil.copyfile(r"{sample}", out_tpl.parent / f"{{vid}}.mp4")
""")
    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe, "yt_dlp_path": yt_dlp},
        "runtime": {
            "poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2,
            "runner_lease_seconds": 2, "cancellation_poll_seconds": 0.1,
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        target = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/activekill1"}).json()
        settings_file = tmp_path / "p2_runner_settings.json"
        settings_file.write_text(settings.model_dump_json(), encoding="utf-8")
        runner_proc = subprocess.Popen(
            [sys.executable, "-c", """
import sys
from pathlib import Path
from app.database import Database
from app.intake import Storage
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            ingest_dir = settings.app.data_dir / "ingestions" / target["id"]
            journal = ingest_dir / "logs" / "processes.jsonl"
            part_file = ingest_dir / "tmp" / "activekill1.mp4.part"
            poll(journal.is_file)
            poll(part_file.is_file)
            started = poll(lambda: next(
                (json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()
                 if '"event": "started"' in line and '"stage": "yt_dlp"' in line),
                None,
            ))
            assert prior_process_alive(started["actual_pid"], started["creation"])
        finally:
            if runner_proc.poll() is None:
                runner_proc.kill()
            runner_proc.wait(timeout=10)

        poll(lambda: not prior_process_alive(started["actual_pid"], started["creation"]), timeout=10)
        assert not prior_process_alive(started["actual_pid"], started["creation"])

        db = client.app.state.db
        def lease_expired():
            with db.read() as session:
                return row(session, "SELECT lease_expires_at FROM runner_lease")["lease_expires_at"] <= time.time()
        poll(lease_expired)
        follow_up = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/afterkill02"}).json()
        with running(settings):
            abandoned = wait_ingestion_terminal(client, target["id"])
            succeeded = wait_ingestion_terminal(client, follow_up["id"])
        assert abandoned["status"] == "INTERRUPTED" and abandoned["source_id"] is None
        assert not (ingest_dir / "tmp").exists()
        assert journal.is_file() and '"event": "started"' in journal.read_text(encoding="utf-8")
        assert succeeded["status"] == "SUCCEEDED" and succeeded["source_id"] is not None
        rec_src = client.get(f"/api/v1/sources/{succeeded['source_id']}").json()
        assert rec_src["source_type"] == "youtube_download"


def test_youtube_download_source_type_recovery_and_obsolete_receipt_rejection(b2_env, caplog):
    client, settings, sample, tmp_path = b2_env
    expected_sha = hashlib.sha256(sample.read_bytes()).hexdigest()
    root = settings.app.data_dir
    db = client.app.state.db

    # Part 1: Crash after publication.json + file publication, BEFORE DB source registration -> recovers as youtube_download
    item_ok = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/ytdlrecov01"}).json()
    settings_file = tmp_path / "ytdl_recov_settings.json"
    settings_file.write_text(settings.model_dump_json(), encoding="utf-8")
    crash_proc = subprocess.run([sys.executable, "-c", """
import os, sys
from pathlib import Path
from app.database import Database
from app.intake import Storage
from app.queue import Queue
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
Queue.finalize_ingestion = lambda *args: os._exit(77)
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)], capture_output=True, text=True, timeout=25)
    assert crash_proc.returncode == 77, crash_proc.stderr
    assert client.get("/api/v1/sources").json() == []

    def lease_expired():
        with db.read() as session:
            return row(session, "SELECT lease_expires_at FROM runner_lease")["lease_expires_at"] <= time.time()

    poll(lease_expired)
    with running(settings):
        done_ok = wait_ingestion_terminal(client, item_ok["id"])
    assert done_ok["status"] == "SUCCEEDED" and done_ok["source_id"] is not None
    recovered_src = client.get(f"/api/v1/sources/{done_ok['source_id']}").json()
    assert recovered_src["source_type"] == "youtube_download"
    assert recovered_src["sha256"] == expected_sha

    # Part 2: Receipt with obsolete source_type="youtube" is rejected cleanly by recovery
    item_old = client.post("/api/v1/sources/youtube", json={"url": "https://youtu.be/ytdloldrc02"}).json()
    bad_dir = root / "ingestions" / item_old["id"]
    bad_dir.mkdir(parents=True, exist_ok=True)
    ok_receipt = json.loads((root / "ingestions" / item_ok["id"] / "publication.json").read_text(encoding="utf-8"))
    bad_source_values = dict(ok_receipt["source_values"])
    bad_source_values["source_type"] = "youtube"
    (bad_dir / "publication.json").write_text(json.dumps({
        "ingestion_id": item_old["id"],
        "source_url": item_old["source_url"],
        "source_values": bad_source_values,
        "published_new_file": True,
    }), encoding="utf-8")
    with db.write.begin() as session:
        session.execute(
            text("UPDATE source_ingestions SET status='RUNNING', started_at='2026-12-03' WHERE id=:id"),
            {"id": item_old["id"]},
        )
    caplog.clear()
    with running(settings):
        done_old = wait_ingestion_terminal(client, item_old["id"])
    assert done_old["status"] == "INTERRUPTED" and done_old["source_id"] is None
    assert any(
        rec.message == "ingestion_publication_receipt_retained"
        and getattr(rec, "fields", {}).get("reason") == "invalid_source_metadata"
        for rec in caplog.records
    )
