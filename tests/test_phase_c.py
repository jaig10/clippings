import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from threading import Event, Thread
import time

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.jobs import row
from app.main import create_app
from app.processes import prior_process_alive
from app.runner import Runner
from app.settings import Settings
from tests.test_phase_b import poll, running, wait_terminal


@pytest.fixture(autouse=True)
def available_test_memory(monkeypatch):
    monkeypatch.setattr("app.resources.available_memory_bytes", lambda: 2 * 1024**3)
    monkeypatch.setattr("app.resources.system_free_bytes", lambda: 3 * 1024**3)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_job_terminal(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
    return poll(lambda: (v := client.get(f"/api/v1/jobs/{job_id}").json()) if client.get(f"/api/v1/jobs/{job_id}").json()["finished_at"] else None, timeout=timeout)


def generate_mp4(ffmpeg: Path, target: Path, duration: int = 1):
    subprocess.run(
        [
            str(ffmpeg), "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=blue:size=80x64:rate=10:duration={duration}",
            "-c:v", "mpeg4", str(target),
        ],
        check=True,
    )


def make_fake_repo(tmp_path: Path, server_body: str) -> tuple[Path, Path]:
    repo = tmp_path / "fake_kitty_repo"
    (repo / "config").mkdir(parents=True, exist_ok=True)
    (repo / "main.py").write_text(server_body, encoding="utf-8")
    (repo / "config" / "settings.yaml").write_text("model: phase1-local\n", encoding="utf-8")
    return repo, Path(sys.executable)


def register_sample(client: TestClient, sample: Path) -> str:
    res = client.post(
        "/api/v1/sources/upload?filename=clip_input.mp4",
        content=sample.read_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert res.status_code in (200, 201), res.text
    return res.json()["id"]


FAKE_KITTY_SERVER = """
import argparse, json, os, shutil, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--config")
sub = parser.add_subparsers(dest="cmd", required=True)
serve = sub.add_parser("serve")
serve.add_argument("--host", default="127.0.0.1")
serve.add_argument("--port", type=int, default=8765)
args = parser.parse_args()

STATE = {
    "mode": os.environ.get("FAKE_KITTY_MODE", "ok"),
    "sample": os.environ.get("FAKE_KITTY_SAMPLE", ""),
    "cancelled": False,
    "resumed": False,
    "job_status": "queued",
    "submit_count": 0,
    "poll_count": 0,
    "started_at": 0.0,
}
MARKER_FILE = os.environ.get("FAKE_KITTY_CANCEL_MARKER", "")

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass
    def reply(self, code, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"ok": True, "app_version": "2.1.0", "api_version": 1})
        elif self.path == "/jobs/1":
            STATE["poll_count"] += 1
            mode = STATE["mode"]
            if STATE["cancelled"]:
                STATE["job_status"] = "cancelled"
            elif not STATE["resumed"]:
                STATE["job_status"] = "queued"
            elif mode in {"slow", "cancel_wait", "structured_cancel"}:
                if STATE["cancelled"]:
                    STATE["job_status"] = "cancelled"
                else:
                    STATE["job_status"] = "running"
            elif mode == "fail":
                STATE["job_status"] = "failed"
            else:
                STATE["job_status"] = "done"
            self.reply(200, {
                "id": 1,
                "status": STATE["job_status"],
                "error": "simulated failure" if STATE["job_status"] == "failed" else "",
                "video_id": "local_fake1234",
            })
        elif self.path == "/jobs/1/log":
            self.reply(200, {"log": "stage=done clips_generated=1 resumed=" + str(STATE["resumed"]), "missing": False})
        elif self.path == "/videos/local_fake1234/clips":
            mode = STATE["mode"]
            if mode == "zero":
                self.reply(200, [])
                return
            clips = [{
                "id": 1, "video_id": "local_fake1234",
                "start_s": 0.0, "end_s": 1.0, "score": 88,
                "hook": "Strong opening", "title": "Strong opening",
                "description": "Clip 1", "scores": {"text": 80},
            }]
            if mode == "partial":
                clips.append({
                    "id": 2, "video_id": "local_fake1234",
                    "start_s": 1.0, "end_s": 2.0, "score": 50,
                    "hook": "Corrupt second", "title": "Corrupt second",
                    "description": "Clip 2", "scores": {"text": 40},
                })
            self.reply(200, clips)
        elif self.path == "/clips/1/words":
            self.reply(200, {"words": [{"start": 0.0, "end": 0.4, "word": "Hello"}, {"start": 0.4, "end": 0.9, "word": "world"}]})
        elif self.path == "/clips/2/words":
            self.reply(200, {"words": []})
        else:
            self.reply(404, {"detail": "not found"})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(raw) if raw else {}
        if self.path == "/videos/local":
            STATE["submit_count"] += 1
            if STATE["mode"] == "already_processed":
                self.reply(200, {"job_id": None, "already_processed": True, "video_id": "local_fake1234"})
                return
            assert Path(body["path"]).is_file()
            ollama_host = os.environ.get("CLIPS_STUDIO_OLLAMA_HOST", "")
            if STATE["mode"] == "check_ollama" and ollama_host:
                import urllib.request
                op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with op.open(ollama_host + "/api/tags", timeout=5) as r:
                    assert r.status == 200
                req = urllib.request.Request(
                    ollama_host + "/api/generate",
                    data=json.dumps({"model": "phase1-local", "prompt": "hi", "format": "json"}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with op.open(req, timeout=5) as r:
                    assert json.loads(r.read())["done"] is True
            self.reply(200, {"job_id": 1, "video_id": "local_fake1234"})
        elif self.path == "/queue/resume":
            STATE["resumed"] = True
            if STATE["mode"] == "structured_cancel":
                from threading import Thread
                from urllib.request import Request, urlopen

                def request_selection():
                    assert float(os.environ["CLIPS_STUDIO_CANDIDATE_ID_SOURCE_DURATION"]) > 0
                    payload = {
                        "model": "phase1-local", "prompt": "fixture", "stream": False,
                        "candidate_selection": {
                            "ids": ["r01-s01"], "remaining_seconds": 30,
                            "deadline": time.monotonic() + 30,
                        },
                    }
                    req = Request(
                        os.environ["CLIPS_STUDIO_OLLAMA_HOST"] + "/api/generate",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with urlopen(req, timeout=30) as response:
                        response.read()

                Thread(target=request_selection, daemon=True).start()
            self.reply(200, {"paused": False})
        elif self.path == "/cancel":
            STATE["cancelled"] = True
            if MARKER_FILE:
                Path(MARKER_FILE).write_text(json.dumps(body), encoding="utf-8")
            self.reply(200, {"cancelling": body.get("video_id")})
        elif self.path in {"/clips/1/export", "/clips/2/export"}:
            folder = Path(body["folder"])
            folder.mkdir(parents=True, exist_ok=True)
            if self.path == "/clips/1/export":
                out = folder / "clip_1.mp4"
                shutil.copyfile(STATE["sample"], out)
            else:
                out = folder / "clip_2.mp4"
                out.write_bytes(b"not-a-valid-mp4")
            self.reply(200, {"exported": [str(out)]})
        else:
            self.reply(404, {"detail": "not found"})

ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
"""


def test_clips_kitty_settings_validation_and_pinned_checkout(tmp_path):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    with pytest.raises(ValidationError):
        Settings.model_validate({
            "engines": {"clips_kitty": {"ollama_host": "http://0.0.0.0:11434"}},
        })
    with pytest.raises(ValidationError):
        Settings.model_validate({
            "engines": {"clips_kitty": {"expected_commit": "not-a-sha"}},
        })

    fake_repo, py_exe = make_fake_repo(tmp_path, "print('stub')\n")
    bad_settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data_bad"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
        "engines": {
            "clips_kitty": {
                "enabled": True,
                "repo_dir": fake_repo,
                "python_path": py_exe,
                "verify_commit": True,
            }
        },
    })
    with TestClient(create_app(bad_settings), base_url="http://127.0.0.1:8080") as client:
        sample = tmp_path / "s.mp4"
        generate_mp4(Path(ffmpeg), sample)
        sid = register_sample(client, sample)
        res = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]})
        assert res.status_code == 422 and res.json()["error"]["code"] == "UNAVAILABLE"

        compare = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "compare", "engines": ["clips_kitty"]})
        assert compare.status_code == 202
        assert compare.json()["executions"][0]["role"] == "compare"

    real_repo = Path("D:/ai/phase1-clippings-20261201/clips-studio")
    real_py = Path("D:/ai/phase1-clippings-20261201/kitty-env/Scripts/python.exe")
    if real_repo.is_dir() and real_py.is_file():
        real_settings = Settings.model_validate({
            "app": {"data_dir": tmp_path / "data_real"},
            "storage": {"minimum_free_space_gib": 0},
            "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
            "engines": {
                "clips_kitty": {
                    "enabled": True,
                    "repo_dir": real_repo,
                    "python_path": real_py,
                    "config_path": Path("D:/ai/phase1-clippings-20261201/kitty-config.yaml"),
                    "verify_commit": True,
                }
            },
        })
        from app.clips_kitty import verify_clips_kitty_settings
        assert verify_clips_kitty_settings(real_settings) == "8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672"


def test_clips_kitty_happy_partial_already_processed_and_retry(tmp_path, monkeypatch):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    sample = tmp_path / "sample.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    repo, py_exe = make_fake_repo(tmp_path, FAKE_KITTY_SERVER)
    port = free_port()
    monkeypatch.setenv("FAKE_KITTY_SAMPLE", str(sample))
    monkeypatch.setenv("FAKE_KITTY_MODE", "ok")

    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
        "runtime": {"poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1},
        "engines": {
            "clips_kitty": {
                "enabled": True,
                "port": port,
                "repo_dir": repo,
                "python_path": py_exe,
                "verify_commit": False,
                "startup_timeout_seconds": 15,
                "execution_timeout_seconds": 20,
                "poll_interval_seconds": 0.1,
            }
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        sid = register_sample(client, sample)
        created = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]})
        assert created.status_code == 202, created.text
        job_id = created.json()["id"]
        assert created.json()["executions"][0]["engine_key"] == "clips_kitty"
        with running(settings):
            done = wait_job_terminal(client, job_id)
        assert done["status"] == "SUCCEEDED", done
        clips = client.get(f"/api/v1/jobs/{job_id}/clips").json()
        assert len(clips) == 1
        assert clips[0]["engine_key"] == "clips_kitty"
        assert clips[0]["title"] == "Strong opening"
        assert clips[0]["transcript_text"] == "Hello world"
        assert clips[0]["source_start_seconds"] == 0.0 and clips[0]["source_end_seconds"] == 1.0
        with client.app.state.db.read() as session:
            clip_row = row(session, "SELECT raw_output_reference FROM clips WHERE id=:id", id=clips[0]["id"])
            assert clip_row["raw_output_reference"] == "clips_kitty:local_fake1234:clip:1"
        exec_dir = settings.app.data_dir / "jobs" / job_id / "executions" / done["executions"][0]["id"]
        assert (exec_dir / "raw" / "provenance.json").is_file()
        assert (exec_dir / "raw" / "kitty_job.log").is_file()
        assert (exec_dir / "raw" / "kitty_clips.json").is_file()
        assert (exec_dir / "raw" / "clip_1_words.json").is_file()
        proc_lines = [json.loads(line) for line in (exec_dir / "logs" / "processes.jsonl").read_text().splitlines()]
        assert any(e["event"] == "started" and e["stage"] == "clips_kitty" for e in proc_lines)
        assert any(e["event"] == "cleaned" and e["stage"] == "clips_kitty" and e["active_processes"] == 0 for e in proc_lines)

        # Partial success: 1 valid clip + 1 corrupt clip preserves valid clip cleanly
        monkeypatch.setenv("FAKE_KITTY_MODE", "partial")
        retried = client.post(f"/api/v1/jobs/{job_id}/retry", json={"all": True})
        assert retried.status_code == 202, retried.text
        partial_id = retried.json()["id"]
        with running(settings):
            partial = wait_job_terminal(client, partial_id)
        assert partial["status"] == "PARTIAL_SUCCESS"
        assert partial["executions"][0]["status"] == "PARTIAL_SUCCESS"
        assert len(client.get(f"/api/v1/jobs/{partial_id}/clips").json()) == 1

        # Already-processed null job_id never attributes stale clips and fails explicitly
        monkeypatch.setenv("FAKE_KITTY_MODE", "already_processed")
        dup_job = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()["id"]
        with running(settings):
            dup_done = wait_job_terminal(client, dup_job)
        assert dup_done["status"] == "FAILED" and dup_done["error_code"] == "ALREADY_PROCESSED"
        assert client.get(f"/api/v1/jobs/{dup_job}/clips").json() == []


def test_clips_kitty_port_conflict_external_service_cancel_and_timeout(tmp_path, monkeypatch):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    sample = tmp_path / "sample.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    repo, py_exe = make_fake_repo(tmp_path, FAKE_KITTY_SERVER)
    monkeypatch.setenv("FAKE_KITTY_SAMPLE", str(sample))

    # 1. Port conflict fails closed when allow_external_service=False
    busy_port = free_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupier:
        occupier.bind(("127.0.0.1", busy_port))
        occupier.listen(1)
        conflict_settings = Settings.model_validate({
            "app": {"data_dir": tmp_path / "data_conflict"},
            "storage": {"minimum_free_space_gib": 0},
            "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
            "runtime": {"poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1},
            "engines": {
                "clips_kitty": {
                    "enabled": True, "port": busy_port, "repo_dir": repo, "python_path": py_exe,
                    "verify_commit": False, "allow_external_service": False,
                }
            },
        })
        with TestClient(create_app(conflict_settings), base_url="http://127.0.0.1:8080") as client:
            sid = register_sample(client, sample)
            jid = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()["id"]
            with running(conflict_settings):
                done = wait_terminal(client, jid)
            assert done["status"] == "FAILED" and done["error_code"] == "PORT_CONFLICT"

    # 2. Timeout sends /cancel and records TIMED_OUT + ENGINE_TIMEOUT with clean process shutdown
    timeout_port = free_port()
    cancel_marker = tmp_path / "timeout_cancel.json"
    monkeypatch.setenv("FAKE_KITTY_MODE", "slow")
    monkeypatch.setenv("FAKE_KITTY_CANCEL_MARKER", str(cancel_marker))
    timeout_settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "data_timeout"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
        "runtime": {"poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1},
        "engines": {
            "clips_kitty": {
                "enabled": True, "port": timeout_port, "repo_dir": repo, "python_path": py_exe,
                "verify_commit": False, "startup_timeout_seconds": 15,
                "execution_timeout_seconds": 0.8, "poll_interval_seconds": 0.1,
            }
        },
    })
    with TestClient(create_app(timeout_settings), base_url="http://127.0.0.1:8080") as client:
        sid = register_sample(client, sample)
        jid = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()["id"]
        with running(timeout_settings):
            done = wait_terminal(client, jid)
        assert done["status"] == "FAILED" and done["error_code"] == "ENGINE_TIMEOUT"
        assert done["executions"][0]["status"] == "TIMED_OUT"
        assert json.loads(cancel_marker.read_text())["video_id"] == "local_fake1234"

    # 3. Live job cancellation while Clips Kitty is running
    cancel_port = free_port()
    live_cancel_marker = tmp_path / "live_cancel.json"
    monkeypatch.setenv("FAKE_KITTY_MODE", "cancel_wait")
    monkeypatch.setenv("FAKE_KITTY_CANCEL_MARKER", str(live_cancel_marker))
    cancel_settings = timeout_settings.model_copy(deep=True)
    cancel_settings.app.data_dir = tmp_path / "data_cancel"
    cancel_settings.engines.clips_kitty.port = cancel_port
    cancel_settings.engines.clips_kitty.execution_timeout_seconds = 30.0
    with TestClient(create_app(cancel_settings), base_url="http://127.0.0.1:8080") as client:
        sid = register_sample(client, sample)
        created = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()
        jid = created["id"]
        eid = created["executions"][0]["id"]
        prov_path = cancel_settings.app.data_dir / "jobs" / jid / "executions" / eid / "raw" / "provenance.json"
        with running(cancel_settings):
            poll(lambda: prov_path.is_file() and json.loads(prov_path.read_text()).get("job_id") == 1)
            assert client.post(f"/api/v1/jobs/{jid}/cancel").status_code == 202
            done = wait_job_terminal(client, jid)
        assert done["status"] == "CANCELLED"
        assert json.loads(live_cancel_marker.read_text())["video_id"] == "local_fake1234"
        assert client.get(f"/api/v1/jobs/{jid}/clips").json() == []

    # 4. External running Clips Kitty service is reused and NOT killed by Runner
    ext_port = free_port()
    monkeypatch.setenv("FAKE_KITTY_MODE", "ok")
    monkeypatch.delenv("FAKE_KITTY_CANCEL_MARKER", raising=False)
    ext_proc = subprocess.Popen([
        str(py_exe), str(repo / "main.py"), "--config", str(repo / "config" / "settings.yaml"),
        "serve", "--host", "127.0.0.1", "--port", str(ext_port),
    ])
    try:
        ext_settings = Settings.model_validate({
            "app": {"data_dir": tmp_path / "data_ext"},
            "storage": {"minimum_free_space_gib": 0},
            "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
            "runtime": {"poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1},
            "engines": {
                "clips_kitty": {
                    "enabled": True, "port": ext_port, "manage_service": False, "allow_external_service": True,
                    "verify_commit": False, "poll_interval_seconds": 0.1,
                }
            },
        })
        poll(lambda: _probe_health(ext_port), timeout=15)
        with TestClient(create_app(ext_settings), base_url="http://127.0.0.1:8080") as client:
            sid = register_sample(client, sample)
            jid = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()["id"]
            with running(ext_settings):
                done = wait_terminal(client, jid)
            assert done["status"] == "SUCCEEDED"
            exec_dir = ext_settings.app.data_dir / "jobs" / jid / "executions" / done["executions"][0]["id"]
            prov = json.loads((exec_dir / "raw" / "provenance.json").read_text())
            assert prov["service_ownership"] == "external_running"
            assert ext_proc.poll() is None  # Runner must NOT kill external service
    finally:
        if ext_proc.poll() is None:
            ext_proc.kill()
        ext_proc.wait(timeout=10)


def _probe_health(port: int) -> bool:
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with op.open(f"http://127.0.0.1:{port}/health", timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


@pytest.mark.parametrize("cancel_active_selection", [False, True], ids=["legacy", "active-selection-cancel"])
def test_clips_kitty_managed_model_server_and_bridge_lifecycle(tmp_path, monkeypatch, cancel_active_selection):
    ffprobe = os.environ.get("CLIPPINGS_TEST_FFPROBE") or shutil.which("ffprobe")
    ffmpeg = os.environ.get("CLIPPINGS_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not ffprobe:
        pytest.skip("Set CLIPPINGS_TEST_FFPROBE and CLIPPINGS_TEST_FFMPEG.")

    sample = tmp_path / "sample.mp4"
    generate_mp4(Path(ffmpeg), sample, duration=1)
    repo, py_exe = make_fake_repo(tmp_path, FAKE_KITTY_SERVER)

    active_marker = tmp_path / "active_selection.json"
    cancel_marker = tmp_path / "cancelled_selection.json"
    checkout_settings = {"repo_dir": repo, "verify_commit": False}
    if cancel_active_selection:
        if os.name != "nt":
            pytest.skip("Managed candidate selection is a Windows profile.")
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run([
            "git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "Fixture checkout",
        ], check=True)
        commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
        monkeypatch.setattr("app.clips_kitty.CANDIDATE_ID_COMMIT", commit)
        checkout_settings = {"candidate_id_selection": True, "candidate_id_repo_dir": repo}
        monkeypatch.setenv("FAKE_KITTY_ACTIVE_SELECTION", str(active_marker))
        monkeypatch.setenv("FAKE_KITTY_CANCEL_MARKER", str(cancel_marker))

    # Fake llama-server script + .cmd/.sh wrapper
    fake_llama_py = tmp_path / "fake_llama.py"
    fake_llama_py.write_text("""
import argparse, json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument("--host"); p.add_argument("--port", type=int)
args, _ = p.parse_known_args()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"status": "ok"}')
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if marker := os.environ.get("FAKE_KITTY_ACTIVE_SELECTION"):
            pending = Path(marker).with_suffix(".pending")
            pending.write_text(json.dumps(payload), encoding="utf-8")
            pending.replace(marker)
            time.sleep(30)
        raw = json.dumps({"choices": [{"message": {"content": '{"clips": []}'}}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
ThreadingHTTPServer((args.host, args.port), H).serve_forever()
""", encoding="utf-8")
    if os.name == "nt":
        llama_bin = tmp_path / "llama-server.cmd"
        llama_bin.write_text(f'@echo off\r\n"{sys.executable}" "{fake_llama_py}" %*\r\n', encoding="ascii")
    else:
        llama_bin = tmp_path / "llama-server"
        llama_bin.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake_llama_py}" "$@"\n', encoding="utf-8")
        llama_bin.chmod(0o755)
    gguf = tmp_path / "model.gguf"
    gguf.write_bytes(b"GGUF")

    kitty_port = free_port()
    llama_port = free_port()
    bridge_port = free_port()
    monkeypatch.setenv("FAKE_KITTY_SAMPLE", str(sample))
    monkeypatch.setenv("FAKE_KITTY_MODE", "structured_cancel" if cancel_active_selection else "check_ollama")

    settings = Settings.model_validate({
        "app": {"data_dir": tmp_path / "d"},
        "storage": {"minimum_free_space_gib": 0},
        "media": {"ffmpeg_path": ffmpeg, "ffprobe_path": ffprobe},
        "runtime": {"poll_seconds": 0.05, "runner_heartbeat_seconds": 0.2, "runner_lease_seconds": 4, "cancellation_poll_seconds": 0.1},
        "engines": {
            "clips_kitty": {
                "enabled": True, "port": kitty_port, "python_path": py_exe,
                **checkout_settings,
                "manage_model_server": True, "llama_server_path": llama_bin, "llama_model_path": gguf,
                "llama_port": llama_port, "ollama_bridge_port": bridge_port,
                "startup_timeout_seconds": 20, "execution_timeout_seconds": 20, "poll_interval_seconds": 0.1,
            }
        },
    })
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8080") as client:
        sid = register_sample(client, sample)
        jid = client.post("/api/v1/jobs", json={"source_id": sid, "mode": "single", "engines": ["clips_kitty"]}).json()["id"]
        with running(settings):
            if cancel_active_selection:
                poll(active_marker.is_file, timeout=15.0)
                payload = json.loads(active_marker.read_text())
                assert payload["response_format"]["type"] == "json_schema"
                assert payload["max_tokens"] == 64
                assert client.post(f"/api/v1/jobs/{jid}/cancel").status_code == 202
            done = wait_job_terminal(client, jid, timeout=30.0)
        assert done["status"] == ("CANCELLED" if cancel_active_selection else "SUCCEEDED"), done
        if cancel_active_selection:
            assert json.loads(cancel_marker.read_text())["video_id"] == "local_fake1234"
        exec_dir = settings.app.data_dir / "jobs" / jid / "executions" / done["executions"][0]["id"]
        prov = json.loads((exec_dir / "raw" / "provenance.json").read_text())
        assert prov["candidate_id_selection"] is cancel_active_selection
        assert prov["model_ownership"] == "runner_owned"
        assert prov["service_ownership"] == "runner_owned"
        proc_lines = [json.loads(line) for line in (exec_dir / "logs" / "processes.jsonl").read_text().splitlines()]
        for stage in ("llama_server", "ollama_bridge", "clips_kitty"):
            assert any(e["event"] == "cleaned" and e["stage"] == stage and e["active_processes"] == 0 for e in proc_lines)
        for port in (llama_port, bridge_port, kitty_port):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                assert probe.connect_ex(("127.0.0.1", port)) != 0


def test_candidate_settings_select_only_derived_checkout_and_gate_existing_snapshots(tmp_path, monkeypatch):
    if os.name != "nt":
        pytest.skip("Managed candidate selection is a Windows profile.")

    from app.clips_kitty import (
        CANDIDATE_ID_COMMIT, CANDIDATE_ID_DURATION_ENV, _engine_env,
        build_clips_kitty_snapshot, verify_clips_kitty_settings,
    )
    from app.diagnostics import IntakeError
    from app.settings import ClipsKittySettings

    base_repo = tmp_path / "original"
    derived_repo, python = make_fake_repo(tmp_path, FAKE_KITTY_SERVER)
    common = dict(enabled=True, python_path=python, repo_dir=base_repo, manage_model_server=True)
    for bad in (
        {"candidate_id_repo_dir": base_repo},
        {"verify_commit": False},
        {"manage_service": False},
        {"manage_model_server": False},
        {"allow_external_service": True},
        {"allow_external_model_server": True},
        {"config_path": base_repo / "config" / "settings.yaml"},
    ):
        config = dict(common, candidate_id_selection=True, candidate_id_repo_dir=derived_repo)
        with pytest.raises(ValidationError):
            ClipsKittySettings(**(config | bad))
    with pytest.raises(ValidationError):
        ClipsKittySettings(**common, candidate_id_repo_dir=derived_repo)
    with pytest.raises(ValidationError):
        ClipsKittySettings(**common, candidate_id_selection=True)

    settings = Settings()
    settings.engines.clips_kitty = ClipsKittySettings(**common)
    baseline = build_clips_kitty_snapshot(settings, settings.engines.clips_kitty.expected_commit)
    assert baseline["repo_dir"] == str(base_repo)
    assert baseline["expected_commit"] == "8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672"
    baseline.pop("candidate_id_selection")  # persisted before this release
    baseline.update(ffmpeg_path=str(tmp_path / "ffmpeg.exe"), ffprobe_path=str(tmp_path / "ffprobe.exe"))
    monkeypatch.setenv(CANDIDATE_ID_DURATION_ENV, "99")
    assert CANDIDATE_ID_DURATION_ENV not in _engine_env(baseline, "http://127.0.0.1:8080", tmp_path)

    settings.engines.clips_kitty = ClipsKittySettings(
        **common, candidate_id_selection=True, candidate_id_repo_dir=derived_repo,
    )
    candidate = build_clips_kitty_snapshot(settings, CANDIDATE_ID_COMMIT)
    assert candidate["expected_commit"] == CANDIDATE_ID_COMMIT
    assert candidate["repo_dir"] == str(derived_repo)
    assert candidate["config_path"] == str(derived_repo / "config" / "settings.yaml")
    config_path = derived_repo / "config" / "settings.yaml"
    settings.engines.clips_kitty.config_path = config_path
    assert build_clips_kitty_snapshot(settings, CANDIDATE_ID_COMMIT)["config_path"] == str(config_path)
    settings.engines.clips_kitty.config_path = base_repo / "config" / "settings.yaml"
    with pytest.raises(IntakeError, match="config/settings.yaml"):
        verify_clips_kitty_settings(settings)
    with pytest.raises(IntakeError, match="config/settings.yaml"):
        build_clips_kitty_snapshot(settings, CANDIDATE_ID_COMMIT)
    settings.engines.clips_kitty.config_path = None

    subprocess.run(["git", "-C", str(derived_repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(derived_repo), "add", "."], check=True)
    subprocess.run([
        "git", "-C", str(derived_repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Fixture checkout",
    ], check=True)
    with pytest.raises(IntakeError, match="does not match pinned commit"):
        verify_clips_kitty_settings(settings)

    commit = subprocess.check_output(["git", "-C", str(derived_repo), "rev-parse", "HEAD"], text=True).strip()
    monkeypatch.setattr("app.clips_kitty.CANDIDATE_ID_COMMIT", commit)
    (derived_repo / "main.py").write_text("changed", encoding="utf-8")
    with pytest.raises(IntakeError, match="unexpected local modifications"):
        verify_clips_kitty_settings(settings)
