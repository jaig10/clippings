# Phase C implementation evidence

**Determination requested:** Independently validate Phase C (Clips Kitty adapter) and decide whether it meets the roadmap acceptance gate and authorizes Phase D (OpenShorts adapter).

## Repository and revision

- Repository `jaig10/clippings`, branch `main`.
- Accepted Phase B2 ancestor `7cf56404b60a96fbde2159ac19e198a831c0f4a0` (acceptance recorded at `a2fe956d8e68bcff26e6df0034d8f548086951c2`).
- Phase C contract gate memo committed at `ea3f4b6` (`docs/PHASE_C_CONTRACT_MEMO.md`).
- No Phase D (OpenShorts), Phase E (comparison/evaluation), or Phase F (SupoClip) work was started.

## Contract gate resolution summary (`docs/PHASE_C_CONTRACT_MEMO.md`)

Verified directly against pinned checkout `D:\ai\phase1-clippings-20261201\clips-studio` at commit `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` (`git status` clean):
- **Startup & config:** `<kitty_python> main.py --config <config> serve --host 127.0.0.1 --port <port>` with `CLIPS_STUDIO_DATA_DIR`, `CLIPS_STUDIO_OLLAMA_HOST`, `CLIPS_STUDIO_FFMPEG`, `CLIPS_STUDIO_FFPROBE`, `HF_HOME`, `YOLO_CONFIG_DIR`.
- **Health, queue & submission:** `GET /health` -> `{"ok": true, "app_version": "2.1.0", "api_version": 1}`; `POST /videos/local` returns `{"job_id": <int|null>, "video_id": <str>, ...}` and requires `POST /queue/resume` because Clips Kitty's SQLite queue defaults to paused (`queue_paused="1"`).
- **Duplicate / already-indexed second run:** Without `force=true`, a repeat run returns `{"job_id": null, "already_processed": true}` (or worker short-circuits returning 0 new clips). Resolved via execution-isolated `CLIPS_STUDIO_DATA_DIR` (`raw/kitty_data`), explicit `force` snapshot propagation, and fail-closed `ALREADY_PROCESSED` handling whenever `job_id is None`.
- **Cancellation, export & transcripts:** `POST /cancel` (`{"video_id": ...}`), `GET /videos/{video_id}/clips`, `POST /clips/{clip_id}/export`, `GET /clips/{clip_id}/words`.

## Implemented behavior

- **Clips Kitty adapter & service lifecycle (`app/clips_kitty.py`, `app/ollama_bridge.py`, `app/processes.py`):**
  - Verifies pinned checkout revision (`8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`) and clean git state before execution (`verify_clips_kitty_settings()`), failing closed with `UNAVAILABLE` on mismatch or missing runtime.
  - Enforces loopback-only binding (`127.0.0.1`) for Clips Kitty, `llama-server`, and the Ollama bridge (`app/ollama_bridge.py`); checks port conflicts (`PORT_CONFLICT`) when managed, and reuses without terminating externally running services when `allow_external_service` / `allow_external_model_server` are explicitly set.
  - Extracted `OwnedProcess` (`start_owned_process`) in `app/processes.py` so `llama_server`, `ollama_bridge`, and `clips_kitty` run inside Win32 Job Object / POSIX group containment, stream logs to execution `logs/`, and record `started` / `cleaned` (`active_processes == 0`) receipts in `logs/processes.jsonl`.
  - Records execution provenance (`raw/provenance.json`), raw job logs (`raw/kitty_job.log`), raw clip inventory (`raw/kitty_clips.json`), and per-clip Whisper word transcripts (`raw/clip_<id>_words.json`), and exports clips into confined `raw/exported/`.
- **Settings, queuing & multi-clip Runner pipeline (`app/settings.py`, `config/settings.example.yaml`, `app/jobs.py`, `app/runner.py`):**
  - Added `ClipsKittySettings` / `EnginesSettings` (disabled by default; validates loopback `ollama_host` and 40-char SHA-1 `expected_commit`).
  - Extended `enqueue()` to accept `"clips_kitty"` in `"single"` mode (`engine_version` recorded as verified commit SHA and full non-secret config snapshotted in `immutable_config_snapshot_json`), while keeping `compare`/`fallback`/`shadow` disabled until Phase E.
  - Extended `Runner.execute()` to execute `produce_clips_kitty()`, normalize/validate multiple candidate clips sequentially through Phase B's `normalize_and_publish()` (assigning unique `ffprobe`/`decode` log stage labels per candidate so multi-clip logs never collide), preserve valid clips as `PARTIAL_SUCCESS` when another candidate fails validation, and map `ENGINE_TIMEOUT` to execution status `TIMED_OUT` and `UNAVAILABLE` to `UNAVAILABLE`.

## Changed files

| File | Purpose |
| --- | --- |
| `docs/PHASE_C_CONTRACT_MEMO.md` | Clips Kitty pinned-checkout (`8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`) contract verification memo resolving LLD Section 23 / Section 10.1 gate. |
| `app/ollama_bridge.py` | Loopback HTTP bridge translating Clips Kitty's Ollama API calls to `llama-server`. |
| `app/processes.py` | Factor `OwnedProcess` (`start_owned_process`) for bounded Job Object / group ownership of long-running managed child services alongside `run_owned()`. |
| `app/settings.py`, `config/settings.example.yaml` | Add optional `engines.clips_kitty` configuration with loopback/commit validation and example defaults. |
| `app/clips_kitty.py` | Clips Kitty adapter: checkout verification, port/ownership checks, managed model/service lifecycle, submission, polling, cancellation, export, word transcript retrieval, and provenance persistence. |
| `app/jobs.py`, `app/runner.py` | Enable `"clips_kitty"` single-job queuing and multi-candidate Phase B normalization, validation, partial-success preservation, and failure/timeout mapping. |
| `tests/test_phase_c.py` | Phase C verification tests for config/revision gates, happy path, partial success, `ALREADY_PROCESSED`, retry, port conflicts, external service reuse, cancellation, timeout, and managed model/bridge lifecycle. |
| `docs/PHASE_C_EVIDENCE.md` | Phase C implementation, test, and live local-source validation evidence. |

## Automated verification performed

```powershell
node --check app/ui/sources.js
& ./.venv/Scripts/python.exe -m compileall -q app tests
$env:CLIPPINGS_TEST_FFMPEG = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe'
$env:CLIPPINGS_TEST_FFPROBE = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m pytest -v tests/test_phase_a.py tests/test_phase_b.py tests/test_phase_b2.py tests/test_phase_c.py
```

- `node --check app/ui/sources.js`: exited `0`.
- `compileall -q app tests`: exited `0`.
- `pytest`: **37 passed**, 0 failed, 0 skipped in `106.99 s` (with 1 pre-existing Starlette `httpx` deprecation warning).

## Real local-source end-to-end runtime check (`verify_c_real_kitty.py`)

Executed `python -m app.operations start` (`127.0.0.1:18084`) managing real pinned Clips Kitty `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` (`D:\ai\phase1-clippings-20261201\clips-studio`, `kitty-env`, `kitty-config.yaml`) and real `llama-server.exe` + `qwen2.5-0.5b-instruct-q4_k_m.gguf` + `app.ollama_bridge` on local source `D:\ai\phase1-clippings-20261201\sample-bridge.mp4`:
- `GET /api/v1/health`: `{"status": "ok", "database": "ok", "schema_version": 4}`.
- `POST /api/v1/sources/register` + `POST /api/v1/jobs` (`engines=["clips_kitty"]`, `mode="single"`): completed `SUCCEEDED` in `183.0 s`.
- **Persisted clip & validation:** 1 clip persisted (`clips/c3e12b72-28b6-46c7-be2c-43d1bc0df03c.mp4`, `width: 1080`, `height: 1920`, `duration_seconds: 26.7`, `has_audio: 1`, `validation_status: "VALID"`, `sha256_match: true`, `has_transcript: true`, `raw_output_reference: "clips_kitty:local_832cf21fd428:clip:1"`).
- **Provenance & process containment:** `provenance.json` recorded `verified_commit: "8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672"`, `model_ownership: "runner_owned"`, `service_ownership: "runner_owned"`, `video_id: "local_832cf21fd428"`, `job_id: 1`; `processes.jsonl` recorded `started` and `cleaned` (`active_processes == 0`) for `llama_server`, `ollama_bridge`, `clips_kitty`, `ffprobe`, and `decode`; raw artifacts (`provenance.json`, `kitty_job.log`, `kitty_clips.json`, `clip_1_words.json`, `exported/`, `kitty_data/`) retained cleanly.
- **Shutdown & cleanup:** `app.operations stop` exited `0`, `start` exited `0`, `PRAGMA integrity_check` returned `ok`, and all loopback ports (`8765`, `18034`, `11434`, `18084`) were released (`true`).

## Known limitations

- UI job submission (`app/ui/`) remains unchanged until Phase E comparison/job views; Phase C jobs are submitted through `POST /api/v1/jobs`.
- `docs/IMPLEMENTATION_ROADMAP.md` Section 4 ledger continues to show Phase B2 `ACCEPTED` / Phase C `AUTHORIZED — NEXT` pending independent review and explicit acceptance of Phase C.
