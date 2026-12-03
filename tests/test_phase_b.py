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
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.database import Database
from app.clips import Artifact
from app.intake import Storage
from app.jobs import row
from app.main import create_app
from app.operations import start
from app.processes import prior_process_alive, run_owned, runner_lock, RunnerLockBusy
from app.queue import LeaseUnavailable, Queue, StaleLease
from app.runner import Runner
from app.settings import Settings


@pytest.fixture
def phase_b(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG for Phase B tests.")
    imports = tmp_path / "imports"
    imports.mkdir()
    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"allowed_import_roots": [imports], "minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
        "runtime": {
            "fixture_enabled": True, "fixture_realtime": False, "poll_seconds": 0.05,
            "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1,
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        yield client, settings, imports


def create_source(phase_b, name="sample.mp4", length=1):
    client, settings, imports = phase_b
    source = imports / name
    subprocess.run([str(settings.media.ffmpeg_path), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    f"color=green:size=80x48:rate=10:duration={length}", "-c:v", "mpeg4", str(source)], check=True)
    result = client.post("/api/v1/sources/register", json={"path": str(source)})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def enqueue(client, source_id, key=None):
    result = client.post("/api/v1/jobs", json={"source_id": source_id, "mode": "single", "engines": ["fixture"]},
                         headers={"Idempotency-Key": key} if key else None)
    return result


def poll(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        outcome = predicate()
        if outcome:
            return outcome
        time.sleep(0.05)
    pytest.fail("Timed out waiting for evidence.")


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


def wait_terminal(client, job_id):
    def terminal():
        value = client.get(f"/api/v1/jobs/{job_id}").json()
        return value if value["finished_at"] else None
    return poll(terminal)


@pytest.mark.skipif(os.name != "nt", reason="Windows sharing contention")
def test_owned_bootstrap_retries_transient_file_contention(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    access = {"ready": 0, "journal": 0}
    original_read = Path.read_text
    original_open = Path.open

    def transient_read(path, *args, **kwargs):
        if path.name == "fixture.ready" and path.is_file() and not access["ready"]:
            access["ready"] += 1
            raise PermissionError(13, "test sharing violation", None, 32)
        return original_read(path, *args, **kwargs)

    def transient_open(path, *args, **kwargs):
        if path.name == "processes.jsonl" and args == ("a",) and not access["journal"]:
            access["journal"] += 1
            raise PermissionError(13, "test sharing violation", None, 32)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", transient_read)
    monkeypatch.setattr(Path, "open", transient_open)
    code, output = run_owned([sys.executable, "-c", "print('owned')"], logs, "fixture", 10, Event(), 5, lambda: None)
    assert code == 0 and output.read_text().strip() == "owned"
    assert access == {"ready": 1, "journal": 1}
    events = [json.loads(line) for line in (logs / "processes.jsonl").read_text().splitlines()]
    assert [event["event"] for event in events] == ["started", "cleaned"]
    assert events[-1]["active_processes"] == 0


def test_migrates_existing_phase_a_database(tmp_path):
    path = tmp_path / "app.db"
    setup = (Path(__file__).parents[1] / "app/migrations/001_sources.sql").read_text()
    database = sqlite3.connect(path)
    with database:
        database.executescript(setup + "\nPRAGMA user_version=1;")
        database.execute("""
            INSERT INTO sources (id,original_name,source_type,stored_path,sha256,size_bytes,duration_seconds,
                width,height,has_video,has_audio,video_codec,category,status,created_at)
            VALUES ('existing','movie.mp4','upload','sources/existing/original.mp4',?,100,1,80,48,1,0,
                'mpeg4','unknown','READY','2026-12-03')
        """, ("0" * 64,))
    database.close()
    db = Database(path)
    try:
        db.migrate()
        db.migrate()
        with db.read() as reader:
            assert row(reader, "SELECT id FROM sources")["id"] == "existing"
            tables = set(reader.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).scalars())
            assert tables == {
                "sources", "processing_jobs", "engine_executions", "clips", "runner_lease", "source_ingestions",
                "blind_review_sessions", "blind_review_items", "evaluations", "candidate_groups",
                "candidate_group_members", "candidate_group_projection",
            }
            assert reader.execute(text("PRAGMA user_version")).scalar_one() == 5
    finally:
        db.close()


def test_sqlite_writer_waits_then_fails_at_busy_timeout(tmp_path):
    db = Database(tmp_path / "app.db")
    db.migrate()
    blocker = db.write_engine.connect()
    attempting, finished = Event(), Event()
    results = SimpleQueue()

    def insert(value):
        with db.write.begin() as session:
            session.execute(text("INSERT INTO contention VALUES (:value)"), {"value": value})

    def contender():
        start = time.monotonic()
        try:
            with db.write_engine.connect() as connection:
                driver = connection.connection.driver_connection

                def mark_begin(statement):
                    if statement == "BEGIN IMMEDIATE":
                        attempting.set()

                driver.set_trace_callback(mark_begin)
                try:
                    with connection.begin():
                        connection.exec_driver_sql("INSERT INTO contention VALUES ('contender')")
                finally:
                    driver.set_trace_callback(None)
            results.put(time.monotonic() - start)
        except Exception as exc:
            results.put(exc)
        finally:
            finished.set()

    worker = Thread(target=contender)
    try:
        with blocker.begin():
            assert blocker.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 5000
            blocker.exec_driver_sql("CREATE TABLE contention (value TEXT PRIMARY KEY)")
        blocking_transaction = blocker.begin()
        blocker.exec_driver_sql("INSERT INTO contention VALUES ('blocker')")
        worker.start()
        assert attempting.wait(2)
        assert not finished.wait(0.25)
        blocking_transaction.commit()
        assert finished.wait(5)
        elapsed = results.get_nowait()
        assert isinstance(elapsed, float) and 0.25 <= elapsed < 5, elapsed

        blocking_transaction = blocker.begin()
        blocker.exec_driver_sql("INSERT INTO contention VALUES ('rolled_back')")
        start = time.monotonic()
        with pytest.raises(OperationalError) as failure:
            insert("timed_out")
        blocked_seconds = time.monotonic() - start
        assert failure.value.orig.sqlite_errorcode == sqlite3.SQLITE_BUSY
        assert 4.8 <= blocked_seconds < 8, blocked_seconds
        blocking_transaction.rollback()
        insert("after_rollback")
        with db.read() as session:
            assert set(session.execute(text("SELECT value FROM contention")).scalars()) == {
                "blocker", "contender", "after_rollback",
            }
            assert session.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
        print(f"SQLite wait succeeded after {elapsed:.3f}s; blocked write failed after {blocked_seconds:.3f}s (SQLITE_BUSY).")
    finally:
        blocker.close()
        if worker.ident is not None:
            worker.join(timeout=8)
        db.close()


def test_fixture_happy_path_queue_fingerprint_and_retained_media(phase_b):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    queued = enqueue(client, source, "replay")
    assert queued.status_code == 202, queued.text
    job = queued.json()
    assert job["status"] == "QUEUED" and job["executions"][0]["status"] == "PENDING"
    assert enqueue(client, source, "replay").json()["id"] == job["id"]
    assert enqueue(client, source).status_code == 409
    other_source = create_source(phase_b, "other.mp4", 2)
    assert enqueue(client, other_source, "replay").json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert client.get(f"/api/v1/sources/{source}/jobs").json()[0]["id"] == job["id"]
    with running(settings):
        done = wait_terminal(client, job["id"])
    assert done["status"] == "SUCCEEDED", done
    assert done["executions"][0]["process_exit_code"] == 0
    clip, = client.get(f"/api/v1/jobs/{job['id']}/clips").json()
    assert clip["source_start_seconds"] is None and clip["source_end_seconds"] is None
    assert clip["validation_status"] == "VALID_WITH_WARNINGS"
    assert json.loads(clip["validation_json"]) == {
        "aspect_ratio": "5:3", "ffprobe_exit_code": 0, "full_decode_exit_code": 0,
        "orientation": "landscape", "warnings": ["MISSING_AUDIO"],
    }
    assert client.get(f"/api/v1/clips/{clip['id']}").json() == clip
    final = settings.app.data_dir / "clips" / f"{clip['id']}.mp4"
    assert hashlib.sha256(final.read_bytes()).hexdigest() == clip["sha256"]
    workspace = settings.app.data_dir / "jobs" / job["id"] / "executions" / job["executions"][0]["id"]
    assert (workspace / "raw/fixture.mp4").exists()
    assert not list((workspace / "scratch").glob("*.part"))
    audit = [json.loads(line) for line in (workspace / "logs/processes.jsonl").read_text().splitlines()]
    assert [item["stage"] for item in audit if item["event"] == "started"] == ["fixture", "ffprobe", "decode"]
    assert all(item["active_processes"] == 0 for item in audit if item["event"] == "cleaned")
    retried = client.post(f"/api/v1/jobs/{job['id']}/retry", json={"all": True})
    assert retried.status_code == 202 and retried.json()["parent_job_id"] == job["id"]
    assert retried.json()["id"] != job["id"] and retried.json()["executions"][0]["id"] != job["executions"][0]["id"]


def test_reconciles_publication_after_process_crash(phase_b, tmp_path, caplog):
    client, settings, _ = phase_b
    source_id = create_source(phase_b)
    job = enqueue(client, source_id).json()
    job_id, execution_id = job["id"], job["executions"][0]["id"]
    root = settings.app.data_dir
    scratch = root / "jobs" / job_id / "executions" / execution_id / "scratch"
    settings_file = tmp_path / "crash-fixture-settings.json"
    settings_file.write_text(settings.model_dump_json(), encoding="utf-8")
    crash = subprocess.run([sys.executable, "-c", """
import os
from pathlib import Path
import sys

from app.database import Database
from app.intake import Storage
from app.queue import Queue
from app.runner import Runner
from app.settings import Settings

settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
storage = Storage(settings)
Queue.record_clip = lambda *args: os._exit(73)
Runner(Database(storage.root / 'app.db'), storage).run()
""", str(settings_file)], capture_output=True, text=True, timeout=25)
    assert crash.returncode == 73, crash.stderr
    receipt_path, = scratch.glob("*.publication.json")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    final = root / receipt["file_path"]
    original_stat = final.stat()
    original = final.read_bytes()
    original_hash = hashlib.sha256(original).hexdigest()
    assert original_hash == receipt["sha256"]
    assert client.get(f"/api/v1/jobs/{job_id}/clips").json() == []
    assert client.get(f"/api/v1/jobs/{job_id}").json()["executions"][0]["status"] == "VALIDATING"

    def bad_receipt(payload=original, **changes):
        clip_id = str(uuid4())
        relative = f"clips/{clip_id}.mp4"
        invalid_path = scratch / f"{clip_id}.publication.json"
        invalid_path.write_text(json.dumps(receipt | {"id": clip_id, "file_path": relative} | changes), encoding="utf-8")
        if payload is not None:
            (root / relative).write_bytes(payload)

    bad_receipt(unexpected_field=True)
    bad_receipt(file_path=f"../clips/{receipt['id']}.mp4")
    bad_receipt(payload=None)
    bad_receipt(payload=original[:-1] + bytes([original[-1] ^ 1]))
    bad_receipt(source_id=str(uuid4()))
    damaged_evidence = {path: path.read_bytes() for path in scratch.glob("*.publication.json") if path != receipt_path}

    db = client.app.state.db

    def lease():
        with db.read() as session:
            return row(session, "SELECT lease_epoch,lease_expires_at FROM runner_lease")

    assert lease()["lease_epoch"] == 1
    poll(lambda: lease()["lease_expires_at"] <= time.time())
    with running(settings):
        assert wait_terminal(client, job_id)["status"] == "INTERRUPTED"
        recovered = poll(lambda: client.get(f"/api/v1/jobs/{job_id}/clips").json())
        poll(lambda: any(record.message == "clip_artifact_needs_reconciliation" for record in caplog.records))
    assert lease()["lease_epoch"] == 2
    assert recovered[0]["id"] == receipt["id"] and recovered[0]["sha256"] == original_hash
    assert client.get(f"/api/v1/jobs/{job_id}").json()["executions"][0]["status"] == "INTERRUPTED"
    assert {path: path.read_bytes() for path in damaged_evidence} == damaged_evidence
    assert len([record for record in caplog.records if record.message == "clip_publication_receipt_retained"]) == 5

    # The same receipt may be seen on every startup. It must not rewrite the registered file or clip row.
    caplog.clear()
    with running(settings):
        poll(lambda: any(record.message == "clip_artifact_needs_reconciliation" for record in caplog.records))
    assert lease()["lease_epoch"] == 3
    assert client.get(f"/api/v1/jobs/{job_id}/clips").json() == recovered
    assert len(recovered) == 1 and final.read_bytes() == original and final.stat().st_mtime_ns == original_stat.st_mtime_ns

    # A receipt claiming a different record for the same ID/path is retained for inspection.
    conflicting_receipt = json.dumps(receipt | {"title": "Conflicting metadata"})
    receipt_path.write_text(conflicting_receipt, encoding="utf-8")
    caplog.clear()
    with running(settings):
        poll(lambda: any(getattr(record, "fields", {}).get("reason") == "clip_id_or_path_conflict"
                         for record in caplog.records))
    assert receipt_path.read_text(encoding="utf-8") == conflicting_receipt
    assert final.read_bytes() == original and client.get(f"/api/v1/jobs/{job_id}/clips").json() == recovered
    print(f"Recovered {len(recovered)} published clip, size={len(original)}, SHA-256={original_hash}, across epochs 1, 2, and 3.")


def test_stale_owner_cannot_update_and_recovery_retains_evidence(phase_b):
    client, settings, _ = phase_b
    job = enqueue(client, create_source(phase_b)).json()
    db = client.app.state.db
    first = Queue(db, 8)
    assert first.acquire() == 1
    claim = first.claim()
    with pytest.raises(ValueError, match="Illegal"):
        first.transition(claim, "SUCCEEDED", "SUCCEEDED")
    second = Queue(db, 8)
    with pytest.raises(LeaseUnavailable):
        second.acquire()
    with db.write.begin() as session:
        session.execute(text("UPDATE runner_lease SET lease_expires_at=0 WHERE id=1"))
    assert second.acquire() == 2
    with pytest.raises(StaleLease):
        first.transition(claim, "RUNNING", "RUNNING")
    with pytest.raises(StaleLease):
        first.record_clip(claim, {})
    first.release()
    second.renew()
    second.release()

    evidence = settings.app.data_dir / "jobs" / job["id"] / "partial.log"
    evidence.parent.mkdir(parents=True)
    evidence.write_bytes(b"partial result")
    with running(settings):
        recovered = wait_terminal(client, job["id"])
    assert recovered["status"] == "INTERRUPTED"
    assert recovered["executions"][0]["status"] == "INTERRUPTED"
    assert evidence.read_bytes() == b"partial result"
    retry = client.post(f"/api/v1/jobs/{job['id']}/retry")
    assert retry.status_code == 202 and retry.json()["parent_job_id"] == job["id"]


def test_real_cancellation_records_heartbeat_and_confirms_cleanup(phase_b):
    client, settings, _ = phase_b
    settings.runtime.fixture_realtime = True
    source = create_source(phase_b, length=30)
    job = enqueue(client, source).json()
    workspace = settings.app.data_dir / "jobs" / job["id"] / "executions" / job["executions"][0]["id"]
    process_log = workspace / "logs/processes.jsonl"
    with running(settings):
        poll(process_log.is_file)
        item = poll(lambda: next((json.loads(line) for line in process_log.read_text().splitlines()
                                 if '"event": "started"' in line), None))
        db = client.app.state.db

        def heartbeat_timestamp():
            with db.read() as session:
                return row(session, "SELECT heartbeat_at FROM runner_lease")["heartbeat_at"]

        start_time = heartbeat_timestamp()
        poll(lambda: heartbeat_timestamp() > start_time)
        cancelled = client.post(f"/api/v1/jobs/{job['id']}/cancel")
        assert cancelled.status_code == 202 and cancelled.json()["cancel_requested_at"]
        done = wait_terminal(client, job["id"])
    assert done["status"] == "CANCELLED" and done["executions"][0]["status"] == "CANCELLED"
    assert not prior_process_alive(item["actual_pid"], item["creation"])
    events = [json.loads(line) for line in process_log.read_text().splitlines()]
    assert events[-1]["event"] == "cleaned" and events[-1]["active_processes"] == 0
    assert client.get(f"/api/v1/jobs/{job['id']}/clips").json() == []


def test_fixture_timeout_is_typed(phase_b):
    client, settings, _ = phase_b
    settings.runtime.fixture_realtime = True
    settings.runtime.fixture_timeout_seconds = 0.1
    job = enqueue(client, create_source(phase_b, length=8)).json()
    with running(settings):
        done = wait_terminal(client, job["id"])
    assert done["status"] == "FAILED"
    assert done["executions"][0]["status"] == "TIMED_OUT" and done["error_code"] == "TIMEOUT"


def test_corrupt_output_is_retained_and_never_registered(phase_b, monkeypatch):
    client, settings, _ = phase_b
    job = enqueue(client, create_source(phase_b)).json()

    def corrupt_candidate(source, raw, storage, snapshot, run, token):
        path = raw / "corrupt.mp4"
        path.write_bytes(b"not media")
        return 0, Artifact(path)

    monkeypatch.setattr("app.runner.produce_fixture", corrupt_candidate)
    with running(settings):
        done = wait_terminal(client, job["id"])
    assert done["status"] == "FAILED" and done["error_code"] == "INVALID_OUTPUT"
    assert client.get(f"/api/v1/jobs/{job['id']}/clips").json() == []
    workspace = settings.app.data_dir / "jobs" / job["id"] / "executions" / job["executions"][0]["id"]
    assert (workspace / "raw/corrupt.mp4").read_bytes() == b"not media"
    assert (workspace / "logs/ffprobe.stderr.log").stat().st_size > 0


def test_live_runner_lock_and_stale_launcher_marker(tmp_path):
    with runner_lock(tmp_path / "runner.lock"):
        with pytest.raises(RunnerLockBusy), runner_lock(tmp_path / "runner.lock"):
            pytest.fail("A live lock cannot be reacquired.")
    current = tmp_path / "current"
    current.write_text("unresolved", encoding="ascii")
    with pytest.raises(RuntimeError, match="prior managed launch"):
        start(tmp_path, 1)
    assert current.read_text(encoding="ascii") == "unresolved"
