# Phase C Contract Verification Memo — Clips Kitty

**Date:** 2026-12-03  
**Authoritative requirement:** `docs/LLD.md` Section 10.1 & Section 23 (`Clips Kitty contract`), `docs/IMPLEMENTATION_ROADMAP.md` Section 5 Phase C  
**Verified checkout:** `D:\ai\phase1-clippings-20261201\clips-studio`  
**Verified Git revision:** `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` (`README: raise the star goal to 800 (#327)`, clean working tree)  
**Verified Python environment:** `D:\ai\phase1-clippings-20261201\kitty-env\Scripts\python.exe`

---

## 1. Confirmed Runtime & API Contract

| Contract Item | Verified Behaviour (`8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`) |
| --- | --- |
| **Revision & Integrity** | Checked out at exact pinned SHA `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` (`git status` clean). Adapter verifies `git -C <repo_dir> rev-parse HEAD` matches configured `expected_commit` before starting or submitting work, failing closed with `UNAVAILABLE` on mismatch. |
| **Startup & Env Config** | `<kitty_python> main.py --config <config.yaml> serve --host 127.0.0.1 --port <port>` launches FastAPI + Uvicorn (`main.py:284-293`, default host `127.0.0.1`, default port `8765`, no auth). `main.py:112-120` honours `CLIPS_STUDIO_OLLAMA_HOST`, `CLIPS_STUDIO_DATA_DIR`, plus `core/binaries.py:61` honours `CLIPS_STUDIO_FFMPEG` and `CLIPS_STUDIO_FFPROBE`, alongside `YOLO_CONFIG_DIR` and `HF_HOME`. |
| **Health Check** | `GET /health` (`server/api.py:901-906`) returns `200 {"ok": true, "app_version": "2.1.0", "api_version": 1}`. `GET /health/preflight` (`server/api.py:908-920`) inspects FFmpeg, Ollama/LLM readiness, and disk space. |
| **Task Submission** | `POST /videos/local` (`server/api.py:1057-1165`) accepts `LocalVideoIn` (`path`, `title`, `force`, `max_clips`, `min_score`, `captions`, etc.). It validates file suffix against `_VIDEO_SUFFIXES`, probes video stream and duration via `ffprobe`, computes deterministic video ID `vid = "local_" + md5(f"{src}\|{size}\|{int(mtime)}")[:12]`, imports into `<data_dir>/downloads/{vid}.mp4`, upserts DB video row, enqueues a `"process"` job, notifies Worker, and returns `{"job_id": <int\|null>, "video_id": <str>, ...}`. |
| **Paused Queue Default** | `core/queue.py:59-66` initializes `PAUSED_KEY = "queue_paused"` to `"1"` (stopped by default). Enqueued jobs sit in `"queued"` until `POST /queue/resume` (`server/api.py:1209-1218`) sets `queue_paused = "0"` and wakes `Worker`. Adapter MUST call `POST /queue/resume` after `POST /videos/local`. |
| **Duplicate / Already-Indexed Source** | In `server/api.py:1136-1137`, if `not body.force and not body.longform and d.shorts_made(vid)`, `POST /videos/local` returns `200 {"job_id": null, "already_processed": true, "video_id": vid}`. Similarly `core/pipeline.py:383-385` checks `if db.shorts_made(video.video_id) and not force:` inside worker execution and returns `[]` with `job.status = "done"` and log `"Already processed (Shorts made before). Use --force to redo."` (verified in Phase 1 `kitty-smoke.log` / `kitty-startup.log`). **Resolution:** Managed executions use an execution-isolated `CLIPS_STUDIO_DATA_DIR` (`executions/<execution_id>/raw/kitty_data`) AND send `"force": true`; if `POST /videos/local` ever returns `job_id is None` (e.g. external service without force), adapter fails explicitly with `ALREADY_PROCESSED` and never attributes pre-existing clips to the new execution. |
| **Task Polling & Logs** | `GET /jobs/{job_id}` (`server/api.py:1175-1184`) returns `{"id", "type", "status", "error", "video_id", "started_at", "finished_at", "log_path", ...}` where observed statuses are `"queued"`, `"running"`, `"done"`, `"failed"`, `"cancelled"`. `GET /jobs/{job_id}/log` (`server/api.py:1376-1394`) returns `{"log": "...", "missing": bool}`. |
| **Cancellation** | `POST /cancel` (`server/api.py:1396-1409`) accepts `CancelIn` (`{"video_id": vid}` or `{"url": ...}`), triggers cooperative `cancel.request_cancel(vid)`, and returns `200 {"cancelling": vid}`. `Worker` stops at next stage boundary (`cancel.check_active()` / `cancel.CancelledError`), marking job `"cancelled"`. For adapter timeout or cancellation, adapter sends `POST /cancel` first, then shuts down/terminates any Runner-owned process tree and confirms `active_processes == 0`. |
| **Output Retrieval & Transcript** | `GET /videos/{video_id}/clips` (`server/api.py:1665-1671`) returns array of clip objects (`id`, `video_id`, `start_s`, `end_s`, `score`, `hook`, `path`, `title`, `description`, `hashtags`, `scores`, `render_opts`, `exported_at`). `POST /clips/{clip_id}/export` (`server/api.py:2469-2496`) with `{"folder": "<dir>"}` copies the clip file safely and returns `{"exported": ["<path>"]}`. `GET /clips/{clip_id}/words` (`server/api.py:2204-2222`) returns `{"words": [{"start", "end", "word"}, ...]}` (and full Whisper transcript lives at `<data_dir>/transcripts/{video_id}.json`). |
| **Shutdown** | `CTRL_BREAK_EVENT` / process termination triggers FastAPI `@app.on_event("shutdown")` (`server/api.py:741-748`), stopping `worker`, `publish_worker`, and watchers cleanly. Adapter enforces Win32 Job Object (`WindowsJob` / `PosixGroup`) containment for Runner-owned processes so zero orphaned child processes (`ffmpeg`, `worker`, model servers) remain. |

---

## 2. Port, Service Ownership & Model Lifecycle Decisions

1. **Loopback Only:** Both Clips Kitty API (`127.0.0.1:<port>`, default `8765`) and local LLM/bridge endpoints (`llama-server` on `127.0.0.1:<llama_port>` default `18034`, Ollama host/bridge on `127.0.0.1:<ollama_bridge_port>` default `11434`) bind exclusively to `127.0.0.1`. Any non-loopback host configuration is rejected during settings validation.
2. **Service Ownership & Port Conflict Handling:**
   - Before spawning a managed Clips Kitty service (`manage_service: true`), the adapter checks whether `127.0.0.1:<port>` is already bound.
   - If the port is occupied:
     - When `allow_external_service: true` AND `GET /health` responds `{"ok": true, ...}`, record `service_ownership = "external_running"`, reuse it without terminating it on exit.
     - Otherwise fail closed with `ENGINE_API_ERROR` / port conflict (never bind a random unconfigured port, and never kill an unowned external process).
   - When managed (`runner_owned`), the adapter launches Clips Kitty inside an owned process group / Win32 Job Object, records PID/start/cleaned receipts in `logs/processes.jsonl`, captures `clips_kitty.stdout.log` / `clips_kitty.stderr.log`, and tears it down cleanly on completion, failure, cancellation, or timeout.
3. **Separate Model Server Lifecycle:**
   - Model inference (`llama-server.exe` + local Ollama HTTP bridge `python -m app.ollama_bridge`, or external Ollama daemon) is decoupled from the Clips Kitty API process.
   - When `manage_model_server: true`: the adapter starts `llama-server.exe` and `app.ollama_bridge` in separate `OwnedProcess` containers (`llama_server` and `ollama_bridge` stages in `processes.jsonl`), verifies readiness via `/health` and `/api/tags`, runs Clips Kitty, and stops both model processes immediately in `finally` after execution completes.
   - If Ollama / model server is already reachable on `ollama_host` and `allow_external_model_server: true` (or `manage_model_server: false`), record `"external_running"` and never terminate it.
4. **Licensing Compliance Note:**
   - Clips Kitty core (`clips-studio`) is AGPL-3.0-or-later (`LICENSE`). Invoking it out-of-process over its local HTTP API from a separate subprocess preserves clean process boundary isolation without incorporating Clips Kitty AGPL modules into our application package.

---

## 3. Contract Gate Verdict

All 9 Phase C contract verification items from `docs/LLD.md` Section 10.1 (startup, health check, task submission, task polling, cancellation, output retrieval, shutdown, service ownership, model lifecycle) plus the duplicate/already-indexed second-run contract (`already_processed` / `job_id: null` / `force: true`) are verified directly against commit `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`. Adapter implementation may now proceed.
