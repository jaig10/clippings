from contextlib import ExitStack
import json
import logging
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from .clips import Artifact, assert_not_cancelled
from .diagnostics import IntakeError
from .intake import local_absolute
from .jobs import json_value, utc_stamp
from .processes import ProcessCancelled, start_owned_process
from .settings import candidate_config_path

LOG = logging.getLogger("clippings.clips_kitty")
CANDIDATE_ID_COMMIT = "c68edb0f87823045d96418fe4972ca1f0cbb5f3d"
CANDIDATE_ID_DURATION_ENV = "CLIPS_STUDIO_CANDIDATE_ID_SOURCE_DURATION"
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_CLOUD_KEYS = (
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "ANTHROPIC_API_KEY",
    "ASSEMBLY_AI_KEY",
    "ASSEMBLYAI_API_KEY",
    "SONIOX_API_KEY",
    "LLM_API_KEY",
    "FAL_KEY",
    "ELEVENLABS_API_KEY",
    "UPLOAD_POST_API_KEY",
)


def _port_is_bound(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host, port))
            return False
        except OSError:
            return True


def _http_json(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 10.0):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                body = json.loads(raw) if raw else None
            except ValueError:
                body = None
            return resp.status, body
    except urllib.error.HTTPError as err:
        raw = err.read()
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = None
        return err.code, body


def _verify_checkout_commit(repo_dir: Path, expected_commit: str, verify_commit: bool) -> str:
    if not local_absolute(repo_dir) or not (repo_dir / "main.py").is_file():
        raise IntakeError("UNAVAILABLE", "Clips Kitty checkout is missing or not configured.", 422)
    if not verify_commit:
        return expected_commit
    try:
        head = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        dirty = subprocess.run(
            ["git", "-C", str(repo_dir), "status", "--porcelain"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise IntakeError("UNAVAILABLE", "Could not verify Clips Kitty repository revision.", 422) from exc
    if head.returncode != 0 or head.stdout.strip() != expected_commit:
        raise IntakeError(
            "UNAVAILABLE",
            f"Clips Kitty checkout revision does not match pinned commit {expected_commit}.",
            422,
        )
    if dirty.returncode != 0 or dirty.stdout.strip():
        raise IntakeError("UNAVAILABLE", "Clips Kitty checkout has unexpected local modifications.", 422)
    return head.stdout.strip()


def verify_clips_kitty_settings(settings) -> str:
    cfg = settings.engines.clips_kitty
    if not cfg.enabled:
        raise IntakeError("UNAVAILABLE", "Clips Kitty is not enabled on this server.", 422)
    if cfg.manage_service:
        repo_dir, expected_commit = _effective_checkout(cfg)
        if repo_dir is None or cfg.python_path is None:
            raise IntakeError("UNAVAILABLE", "Clips Kitty checkout or Python interpreter is not configured.", 422)
        if not local_absolute(cfg.python_path) or not cfg.python_path.is_file():
            raise IntakeError("UNAVAILABLE", "Clips Kitty Python interpreter is unavailable.", 422)
        config_file = _effective_config(cfg, repo_dir)
        if not local_absolute(config_file) or not config_file.is_file():
            raise IntakeError("UNAVAILABLE", "Clips Kitty configuration file was not found.", 422)
        verified_commit = _verify_checkout_commit(repo_dir, expected_commit, cfg.verify_commit)
    else:
        if not cfg.allow_external_service:
            raise IntakeError("UNAVAILABLE", "Clips Kitty has both managed and external service disabled.", 422)
        if cfg.repo_dir is not None and cfg.verify_commit:
            verified_commit = _verify_checkout_commit(cfg.repo_dir, cfg.expected_commit, True)
        else:
            verified_commit = cfg.expected_commit
    if cfg.manage_model_server:
        for path, desc in (
            (cfg.llama_server_path, "llama-server executable"),
            (cfg.llama_model_path, "GGUF model file"),
        ):
            if path is None or not local_absolute(path) or not path.is_file():
                raise IntakeError("UNAVAILABLE", f"Clips Kitty {desc} is unavailable.", 422)
    return verified_commit


def _effective_checkout(cfg) -> tuple[Path | None, str]:
    if cfg.candidate_id_selection:
        return cfg.candidate_id_repo_dir, CANDIDATE_ID_COMMIT
    return cfg.repo_dir, cfg.expected_commit


def _effective_config(cfg, repo_dir: Path | None) -> Path | None:
    if cfg.candidate_id_selection:
        return _pinned_candidate_config(repo_dir, cfg.config_path)
    return cfg.config_path or (repo_dir / "config" / "settings.yaml" if repo_dir else None)


def _pinned_candidate_config(repo_dir: Path | None, explicit: Path | None) -> Path:
    try:
        return candidate_config_path(repo_dir, explicit)
    except ValueError as exc:
        raise IntakeError("UNAVAILABLE", str(exc), 422) from exc


def build_clips_kitty_snapshot(settings, verified_commit: str) -> dict:
    cfg = settings.engines.clips_kitty
    repo_dir, expected_commit = _effective_checkout(cfg)
    config_file = _effective_config(cfg, repo_dir)
    return {
        "expected_commit": expected_commit,
        "candidate_id_selection": cfg.candidate_id_selection,
        "verified_commit": verified_commit,
        "verify_commit": cfg.verify_commit,
        "host": cfg.host,
        "port": cfg.port,
        "repo_dir": str(repo_dir) if repo_dir else None,
        "python_path": str(cfg.python_path) if cfg.python_path else None,
        "config_path": str(config_file) if config_file else None,
        "manage_service": cfg.manage_service,
        "allow_external_service": cfg.allow_external_service,
        "ollama_host": cfg.ollama_host,
        "yolo_config_dir": str(cfg.yolo_config_dir) if cfg.yolo_config_dir else None,
        "hf_home": str(cfg.hf_home) if cfg.hf_home else None,
        "manage_model_server": cfg.manage_model_server,
        "allow_external_model_server": cfg.allow_external_model_server,
        "llama_server_path": str(cfg.llama_server_path) if cfg.llama_server_path else None,
        "llama_model_path": str(cfg.llama_model_path) if cfg.llama_model_path else None,
        "llama_port": cfg.llama_port,
        "llama_model_alias": cfg.llama_model_alias,
        "ollama_bridge_port": cfg.ollama_bridge_port,
        "startup_timeout_seconds": cfg.startup_timeout_seconds,
        "execution_timeout_seconds": cfg.execution_timeout_seconds,
        "poll_interval_seconds": cfg.poll_interval_seconds,
        "max_clips": cfg.max_clips,
        "min_score": cfg.min_score,
        "captions": cfg.captions,
        "force": cfg.force,
    }


def _wait_http_ready(url: str, proc, timeout_seconds: float, token, assert_owner, check_body=None, label="service"):
    deadline = time.monotonic() + timeout_seconds
    while True:
        assert_owner()
        assert_not_cancelled(token)
        if proc is not None and proc.poll() is not None:
            raise IntakeError(
                "ENGINE_CRASH",
                f"Clips Kitty {label} exited prematurely with code {proc.returncode}.",
                422,
            )
        try:
            status, body = _http_json(url, timeout=2.0)
            if status == 200 and (check_body is None or check_body(body)):
                return body
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            pass
        if time.monotonic() >= deadline:
            raise IntakeError("ENGINE_TIMEOUT", f"Clips Kitty {label} did not become ready in time.", 504)
        token.wait(0.25)


def _write_provenance(path: Path, provenance: dict, storage):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    storage.retry(lambda: os.replace(pending, path))


def _engine_env(snapshot: dict, ollama_url: str, kitty_data: Path, source_duration=None) -> dict[str, str]:
    env = os.environ.copy()
    env.pop(CANDIDATE_ID_DURATION_ENV, None)
    if source_duration is not None:
        env[CANDIDATE_ID_DURATION_ENV] = str(source_duration)
    for key in _CLOUD_KEYS:
        env.pop(key, None)
    ffmpeg_dir = str(Path(snapshot["ffmpeg_path"]).parent)
    env["PATH"] = ffmpeg_dir + os.pathsep + env.get("PATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONUTF8"] = "1"
    env["CLIPS_STUDIO_DATA_DIR"] = str(kitty_data)
    env["CLIPS_STUDIO_OLLAMA_HOST"] = ollama_url
    env["CLIPS_STUDIO_FFMPEG"] = snapshot["ffmpeg_path"]
    env["CLIPS_STUDIO_FFPROBE"] = snapshot["ffprobe_path"]
    if snapshot.get("yolo_config_dir"):
        env["YOLO_CONFIG_DIR"] = snapshot["yolo_config_dir"]
    if snapshot.get("hf_home"):
        env["HF_HOME"] = snapshot["hf_home"]
    return env


def _request_remote_cancel(base: str, video_id: str | None):
    if not video_id:
        return
    try:
        _http_json(f"{base}/cancel", method="POST", payload={"video_id": video_id}, timeout=5.0)
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        pass


def _export_candidates(base: str, raw: Path, video_id: str, clips_data: list[dict]) -> list[Artifact]:
    exported_dir = raw / "exported"
    exported_dir.mkdir(exist_ok=True)
    exported_root = exported_dir.resolve(strict=True)
    artifacts: list[Artifact] = []
    for item in clips_data:
        clip_id = item.get("id")
        if clip_id is None:
            continue
        code, exported = _http_json(
            f"{base}/clips/{clip_id}/export",
            method="POST",
            payload={"folder": str(exported_dir)},
            timeout=30.0,
        )
        if code != 200 or not isinstance(exported, dict):
            raise IntakeError("ENGINE_API_ERROR", f"Clips Kitty failed to export clip {clip_id}.", 502)
        paths = exported.get("exported") or []
        if len(paths) != 1:
            raise IntakeError("INVALID_OUTPUT", f"Clips Kitty returned unexpected export count for clip {clip_id}.", 422)
        candidate = Path(paths[0]).resolve(strict=True)
        if not candidate.is_relative_to(exported_root) or not candidate.is_file():
            raise IntakeError("INVALID_OUTPUT", f"Exported clip {clip_id} escaped the execution directory.", 422)

        transcript_text = None
        try:
            w_code, words_payload = _http_json(f"{base}/clips/{clip_id}/words", timeout=10.0)
            if w_code == 200 and isinstance(words_payload, dict):
                (raw / f"clip_{clip_id}_words.json").write_text(
                    json_value(words_payload) + "\n", encoding="utf-8",
                )
                words = [str(w.get("word", "")).strip() for w in words_payload.get("words") or []]
                joined = " ".join(w for w in words if w)
                transcript_text = joined or None
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            pass

        title = (item.get("title") or item.get("hook") or "").strip() or None
        description = (item.get("description") or "").strip() or None
        artifacts.append(Artifact(
            path=candidate,
            native_reference=f"clips_kitty:{video_id}:clip:{clip_id}",
            title=title,
            description=description,
            source_start=item.get("start_s"),
            source_end=item.get("end_s"),
            transcript_text=transcript_text,
        ))
    return artifacts


def produce_clips_kitty(
    source: dict,
    raw: Path,
    logs: Path,
    storage,
    snapshot: dict,
    token,
    grace: float,
    assert_owner,
) -> tuple[int, list[Artifact]]:
    host = snapshot["host"]
    port = int(snapshot["port"])
    base = f"http://{host}:{port}"
    kitty_data = raw / "kitty_data"
    kitty_data.mkdir(exist_ok=True)
    candidate_id_selection = snapshot.get("candidate_id_selection", False)
    provenance_path = raw / "provenance.json"
    provenance = {
        "engine_key": "clips_kitty",
        "candidate_id_selection": candidate_id_selection,
        "expected_commit": snapshot["expected_commit"],
        "verified_commit": snapshot["verified_commit"],
        "host": host,
        "port": port,
        "started_at": utc_stamp(),
        "model_ownership": "external_or_unmanaged",
        "service_ownership": None,
        "video_id": None,
        "job_id": None,
    }
    _write_provenance(provenance_path, provenance, storage)

    source_file = (storage.root / source["stored_path"]).resolve(strict=True)
    if not source_file.is_relative_to(storage.sources) or not source_file.is_file():
        raise IntakeError("STORAGE_ERROR", "Registered source file is unavailable.", 500)

    source_duration = None
    config_path = snapshot["config_path"]
    if candidate_id_selection:
        if not (
            os.name == "nt" and snapshot["manage_service"] and snapshot["manage_model_server"]
            and snapshot["verify_commit"] and snapshot.get("repo_dir")
            and not snapshot["allow_external_service"] and not snapshot["allow_external_model_server"]
            and snapshot["expected_commit"] == snapshot["verified_commit"] == CANDIDATE_ID_COMMIT
        ):
            raise IntakeError("UNAVAILABLE", "Clips Kitty candidate selection snapshot is inconsistent.", 422)
        if not config_path:
            raise IntakeError("UNAVAILABLE", "Clips Kitty candidate selection snapshot lacks a config path.", 422)
        config_path = str(_pinned_candidate_config(Path(snapshot["repo_dir"]), Path(config_path)))
        source_duration = source.get("duration_seconds")
        if (source_file.suffix.lower() != ".mp4" or type(source_duration) not in (int, float)
                or not math.isfinite(source_duration) or source_duration <= 0):
            raise IntakeError("INPUT_REJECTED", "Clips Kitty candidate selection requires a probed local MP4.", 422)

    if snapshot["manage_service"] and snapshot.get("repo_dir"):
        _verify_checkout_commit(Path(snapshot["repo_dir"]), snapshot["expected_commit"], bool(snapshot["verify_commit"]))

    ollama_url = snapshot["ollama_host"]
    video_id = None
    job_id = None

    with ExitStack() as stack:
        if snapshot["manage_model_server"]:
            bridge_port = int(snapshot["ollama_bridge_port"])
            llama_port = int(snapshot["llama_port"])
            bridge_base = f"http://127.0.0.1:{bridge_port}"
            external_model_ok = False
            if snapshot["allow_external_model_server"] and _port_is_bound("127.0.0.1", bridge_port):
                try:
                    code, _ = _http_json(f"{bridge_base}/api/tags", timeout=2.0)
                    external_model_ok = code == 200
                except (urllib.error.URLError, OSError, TimeoutError, ValueError):
                    external_model_ok = False
            if external_model_ok:
                provenance["model_ownership"] = "external_running"
                ollama_url = bridge_base
            else:
                if _port_is_bound("127.0.0.1", llama_port) or _port_is_bound("127.0.0.1", bridge_port):
                    raise IntakeError(
                        "PORT_CONFLICT",
                        f"Clips Kitty model server loopback port ({llama_port} or {bridge_port}) is already in use.",
                        409,
                    )
                llama_cmd = [
                    snapshot["llama_server_path"],
                    "--host", "127.0.0.1",
                    "--port", str(llama_port),
                    "-m", snapshot["llama_model_path"],
                    "--alias", snapshot["llama_model_alias"],
                    "-c", "4096",
                    "-t", "3",
                    "-np", "1",
                    "-ngl", "0",
                ]
                llama_proc = stack.enter_context(start_owned_process(
                    llama_cmd, logs, "llama_server", token, grace, assert_owner,
                    cwd=Path(snapshot["llama_server_path"]).parent,
                ))
                _wait_http_ready(
                    f"http://127.0.0.1:{llama_port}/health",
                    llama_proc,
                    snapshot["startup_timeout_seconds"],
                    token,
                    assert_owner,
                    label="llama-server",
                )
                bridge_cmd = [
                    sys.executable,
                    "-m", "app.ollama_bridge",
                    "--host", "127.0.0.1",
                    "--port", str(bridge_port),
                    "--upstream", f"http://127.0.0.1:{llama_port}/v1/chat/completions",
                    "--model", snapshot["llama_model_alias"],
                ]
                if candidate_id_selection:
                    bridge_cmd.append("--candidate-id-selection")
                bridge_proc = stack.enter_context(start_owned_process(
                    bridge_cmd, logs, "ollama_bridge", token, grace, assert_owner,
                    cwd=Path(__file__).resolve().parents[1],
                ))
                _wait_http_ready(
                    f"{bridge_base}/api/tags",
                    bridge_proc,
                    snapshot["startup_timeout_seconds"],
                    token,
                    assert_owner,
                    label="ollama-bridge",
                )
                provenance["model_ownership"] = "runner_owned"
                ollama_url = bridge_base
            _write_provenance(provenance_path, provenance, storage)

        service_proc = None
        if _port_is_bound(host, port):
            if not snapshot["allow_external_service"]:
                raise IntakeError(
                    "PORT_CONFLICT",
                    f"Clips Kitty loopback port {port} is already bound.",
                    409,
                )
            try:
                h_code, health = _http_json(f"{base}/health", timeout=3.0)
            except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
                raise IntakeError(
                    "PORT_CONFLICT",
                    f"Loopback port {port} is bound but did not respond to Clips Kitty /health.",
                    409,
                ) from exc
            if h_code != 200 or not isinstance(health, dict) or not health.get("ok"):
                raise IntakeError(
                    "PORT_CONFLICT",
                    f"Loopback port {port} did not return a healthy Clips Kitty response.",
                    409,
                )
            provenance["service_ownership"] = "external_running"
            provenance["health"] = health
        else:
            if not snapshot["manage_service"]:
                raise IntakeError("UNAVAILABLE", "External Clips Kitty service is not running.", 422)
            env = _engine_env(snapshot, ollama_url, kitty_data, source_duration)
            kitty_cmd = [
                snapshot["python_path"],
                "main.py",
                "--config",
                config_path,
                "serve",
                "--host",
                host,
                "--port",
                str(port),
            ]
            service_proc = stack.enter_context(start_owned_process(
                kitty_cmd,
                logs,
                "clips_kitty",
                token,
                grace,
                assert_owner,
                env=env,
                cwd=Path(snapshot["repo_dir"]),
            ))
            provenance["service_ownership"] = "runner_owned"
            health = _wait_http_ready(
                f"{base}/health",
                service_proc,
                snapshot["startup_timeout_seconds"],
                token,
                assert_owner,
                check_body=lambda body: isinstance(body, dict) and bool(body.get("ok")),
                label="API server",
            )
            provenance["health"] = health
        _write_provenance(provenance_path, provenance, storage)

        assert_owner()
        assert_not_cancelled(token)

        submit_payload = {
            "path": str(source_file),
            "title": source["original_name"],
            "force": bool(snapshot["force"]),
            "max_clips": int(snapshot["max_clips"]),
            "min_score": int(snapshot["min_score"]),
            "captions": bool(snapshot["captions"]),
        }
        try:
            s_code, submit = _http_json(f"{base}/videos/local", method="POST", payload=submit_payload, timeout=60.0)
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
            raise IntakeError("ENGINE_API_ERROR", f"Clips Kitty submission failed: {exc}", 502) from exc
        if s_code != 200 or not isinstance(submit, dict):
            detail = submit.get("detail") if isinstance(submit, dict) else s_code
            raise IntakeError("ENGINE_API_ERROR", f"Clips Kitty rejected submission: {detail}", 422)

        video_id = submit.get("video_id")
        job_id = submit.get("job_id")
        provenance["video_id"] = video_id
        provenance["job_id"] = job_id
        _write_provenance(provenance_path, provenance, storage)
        if job_id is None or submit.get("already_processed"):
            raise IntakeError(
                "ALREADY_PROCESSED",
                "Clips Kitty reported that this source was already indexed and returned no job_id.",
                409,
            )

        try:
            r_code, _ = _http_json(f"{base}/queue/resume", method="POST", payload={}, timeout=10.0)
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
            _request_remote_cancel(base, video_id)
            raise IntakeError("ENGINE_API_ERROR", f"Could not resume Clips Kitty queue: {exc}", 502) from exc
        if r_code != 200:
            _request_remote_cancel(base, video_id)
            raise IntakeError("ENGINE_API_ERROR", f"Clips Kitty /queue/resume returned HTTP {r_code}.", 502)

        exec_deadline = time.monotonic() + float(snapshot["execution_timeout_seconds"])
        terminal_job = None
        while True:
            try:
                assert_owner()
                assert_not_cancelled(token)
            except Exception:
                _request_remote_cancel(base, video_id)
                raise

            if service_proc is not None and service_proc.poll() is not None:
                raise IntakeError(
                    "ENGINE_CRASH",
                    f"Clips Kitty server exited unexpectedly with code {service_proc.returncode}.",
                    422,
                )

            try:
                j_code, job_state = _http_json(f"{base}/jobs/{job_id}", timeout=10.0)
            except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
                if time.monotonic() >= exec_deadline:
                    _request_remote_cancel(base, video_id)
                    raise IntakeError("ENGINE_TIMEOUT", "Clips Kitty exceeded its execution deadline.", 504) from exc
                token.wait(float(snapshot["poll_interval_seconds"]))
                continue

            if j_code != 200 or not isinstance(job_state, dict):
                raise IntakeError("ENGINE_API_ERROR", f"Clips Kitty /jobs/{job_id} returned HTTP {j_code}.", 502)
            status_val = str(job_state.get("status") or "").lower()
            if status_val in {"done", "failed", "cancelled", "error"}:
                terminal_job = job_state
                break

            if time.monotonic() >= exec_deadline:
                _request_remote_cancel(base, video_id)
                raise IntakeError("ENGINE_TIMEOUT", "Clips Kitty exceeded its execution deadline.", 504)

            if token.wait(float(snapshot["poll_interval_seconds"])):
                _request_remote_cancel(base, video_id)
                raise ProcessCancelled

        try:
            l_code, log_payload = _http_json(f"{base}/jobs/{job_id}/log", timeout=10.0)
            if l_code == 200 and isinstance(log_payload, dict) and log_payload.get("log"):
                (raw / "kitty_job.log").write_text(str(log_payload["log"]), encoding="utf-8")
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            pass

        term_status = str(terminal_job.get("status") or "").lower()
        provenance["terminal_status"] = term_status
        provenance["finished_at"] = utc_stamp()
        _write_provenance(provenance_path, provenance, storage)

        if term_status == "cancelled":
            raise ProcessCancelled
        if term_status in {"failed", "error"}:
            err_text = str(terminal_job.get("error") or "Clips Kitty job failed.").strip()[:240]
            raise IntakeError("ENGINE_CRASH", err_text, 422)

        c_code, clips_payload = _http_json(f"{base}/videos/{video_id}/clips", timeout=15.0)
        if c_code != 200 or not isinstance(clips_payload, list):
            raise IntakeError("ENGINE_API_ERROR", "Clips Kitty failed to return clip inventory.", 502)
        (raw / "kitty_clips.json").write_text(json.dumps(clips_payload, indent=2) + "\n", encoding="utf-8")
        if not clips_payload:
            raise IntakeError("ZERO_OUTPUT", "Clips Kitty completed without producing candidate clips.", 422)

        artifacts = _export_candidates(base, raw, video_id, clips_payload)
        if not artifacts:
            raise IntakeError("ZERO_OUTPUT", "Clips Kitty returned no exportable candidate clips.", 422)
        return 0, artifacts
