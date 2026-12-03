# Initial-Release Integration & Final-Acceptance Evidence

## 1. Scope and Baseline

- **Tested runtime baseline commit:** `e59f27c7f0d5ac339c82ee277554bd2e426fd24e` (`Enforce native engine resource preflight for release integration`), built on accepted scope amendment `3e37692e0d8c02971520b5685b7b8fce8a4dc215` and accepted Phase A–E Core baselines.
- **Documentation & evidence commits on top of `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`:**
  - `654e95ceff1d4fe0bb15575882d2c7c512b8c798` (`Complete initial-release integration verification and LLD reconciliation`): added/updated `docs/LLD.md`, `docs/RELEASE_INTEGRATION_EVIDENCE.md`, and `evidence/release-integration-windows.json` with **zero application/source/runtime code changes**.
  - This closure commit modifies **documentation files only** (`docs/IMPLEMENTATION_ROADMAP.md` and `docs/RELEASE_INTEGRATION_EVIDENCE.md`), again with **zero application/source/runtime code changes** relative to tested commit `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`.
- **Provenance of `evidence/release-integration-windows.json`:** The live Windows runtime integration run was executed directly against `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`; its `"repo_commit": "e59f27c7f0d5ac339c82ee277554bd2e426fd24e"` field truthfully identifies the exact code revision executed and has not been rewritten. Because all subsequent commits modify only documentation and evidence records (`docs/` and `evidence/`), no application runtime behaviour changed after `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`.
- **Reviewer scope decision (`docs/IMPLEMENTATION_ROADMAP.md` Sections 4, 10 & 11):**
  - Phase F (SupoClip remote adapter) is `INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE` (no Linux endpoint configured; SupoClip adapter and remote integration test deferred).
  - LLD Section 22 criterion 17 (SupoClip HTTPS default transport) is explicitly **DEFERRED** with Phase F.
  - LLD Section 22 criterion 16 is verified: the native Windows application starts, remains usable, and completes native integration with SupoClip completely absent.
  - Automatic evaluator execution, automatic editorial scores, automatic clip ranking, YouTube publishing, and YouTube Analytics remain disabled/excluded.

## 2. Files Changed Since `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`

- `docs/LLD.md` (`654e95c`): Reconciled Section 8.1 input-method wording with Sections 1.2/5.2/16.1 (`POST /api/v1/sources/upload`, `POST /api/v1/sources/register`, and accepted Phase B2 `POST /api/v1/sources/youtube`) and updated Section 23 open-items/gates table for Phases A–E Core acceptance and Phase F deferral.
- `evidence/release-integration-windows.json` (`654e95c`): Sanitized Windows live end-to-end verification report captured against `app.operations start`/`stop` on `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`.
- `docs/IMPLEMENTATION_ROADMAP.md`: Recorded the explicit Phase F initial-release deferral disposition in Section 5 & Section 10 alongside the existing Section 4 ledger entry (`INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE`), preserving historical accepted Phase A–E records and leaving initial-release acceptance unmarked pending reviewer verdict.
- `docs/RELEASE_INTEGRATION_EVIDENCE.md`: This final-acceptance evidence summary, provenance clarification, and criterion matrix.

## 3. LLD Section 22 & Roadmap Section 10 Verification Matrix

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | API and Runner start/stop locally without Docker or WSL2 | `PASS` | Verified via `python -m app.operations start`/`stop` across Stages 1, 2, and 3 (`evidence/release-integration-windows.json`), `GET /api/v1/health` -> `schema_version: 5`. |
| 2 | Sources can be uploaded and registered safely | `PASS` | Verified live `POST /api/v1/sources/register` on `sample-bridge.mp4` (`8c646876...`) and live streamed `POST /api/v1/sources/upload` (`201 Created`). |
| 3 | Large uploads stream to D: without default C: multipart spooling | `PASS` | Raw request-body streaming to `<data_dir>/tmp` verified live (`POST /api/v1/sources/upload?filename=...`) and by `tests/test_phase_a.py`. |
| 4 | Upload size limits are enforced during streaming | `PASS` | `uploads.max_upload_bytes` streaming enforcement verified in `tests/test_phase_a.py`. |
| 5 | Local-file registration is confined to configured import roots | `PASS` | Verified live outside-root rejection (`403` for `C:\Windows\win.ini`) alongside `allowed_import_roots` registration of `sample-bridge.mp4`. |
| 6 | Source content is SHA-256 hashed and duplicate content is detected | `PASS` | Verified live upload deduplication of `sample-bridge.mp4` (`200`, returned existing `source_id` `6d6f61c9-f429-4569-9c81-508cd25b6f9f` with `sha256` `8c646876...`). |
| 7 | Source metadata and category persist across restart | `PASS` | Verified across Stage 1 -> `stop` -> Stage 2 `start` (`GET /api/v1/sources/{id}`). |
| 8 | Jobs persist and recover sensibly after restart | `PASS` | Verified across Stage 2 -> `stop` -> Stage 3 `start` (`GET /api/v1/jobs/a375ecab-86b1-4405-8ef7-5dc03ea15bc7`) and `tests/test_phase_b.py`. |
| 9 | Duplicate active job submissions are prevented | `PASS` | Covered by SQLite schema partial index + `tests/test_phase_b.py`. |
| 10 | Only one Runner and one active engine execute at a time | `PASS` | Single `runner_lock` + sequential `compare` executions (`clips_kitty` finished `19:20:17.077545+00:00` before `openshorts` started `19:20:17.082316+00:00`). |
| 11 | Runner heartbeat remains independent of blocking engine execution | `PASS` | Covered by background heartbeat thread in `app/runner.py` and `tests/test_phase_b.py` / `tests/test_phase_c.py`. |
| 12 | Lease fencing prevents stale Runner state writes | `PASS` | Covered by `Queue.fenced` epoch checks in `app/queue.py` and `tests/test_phase_b.py`. |
| 13 | API remains responsive during engine work | `PASS` | Polled `GET /api/v1/jobs/{id}` continuously during real `clips_kitty` (`175.6s`) and `openshorts` (`107.3s`) runs without blocking. |
| 14 | Cancellation reaches active adapters and does not falsely report success | `PASS` | Verified live `POST /api/v1/jobs/64496b40-04b0-4e6d-99ce-df9394c8269e/cancel` on a `RUNNING` `openshorts` job -> terminal `CANCELLED`, `published_clips: 0`, `active_processes: 0`. |
| 15 | Clips Kitty and OpenShorts use pinned Phase 1-qualified profiles or report `UNAVAILABLE` | `PASS` | Strict preflight (`RESOURCE_PREFLIGHT_FAILED`) -> `UNAVAILABLE` verified; workstation config executed pinned Clips Kitty (`8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`) and OpenShorts (`3200a8690526e22640950bb9ad450ee8e1263762`, patch SHA-256 `c2ad8bea...`) with `SUCCEEDED`. |
| 16 | SupoClip is optional and cannot block local engines when unconfigured | `PASS` | `GET /api/v1/engines` lists only `clips_kitty`, `openshorts`, `fixture` (`supoclip` absent); full integrated E2E succeeded with zero SupoClip config or endpoint. |
| 17 | SupoClip transport uses HTTPS by default | `DEFERRED` | Intentionally deferred with Phase F (`docs/IMPLEMENTATION_ROADMAP.md` Section 10). |
| 18 | Each execution retains immutable config/version/transcript provenance and logs | `PASS` | Verified `request.json`, `config.snapshot.json`, `logs/resource-preflight.json`, `logs/processes.jsonl`, and `raw/provenance.json` for both engines (`transcript_source: "local_asr"` recorded for OpenShorts). |
| 19 | Shared clip normalization and validation are used by every engine | `PASS` | All 4 compare clips (`3` `clips_kitty`, `1` `openshorts`) normalized and published identically (`1080x1920`, `h264`, `aac`, `VALID`). |
| 20 | Compare continues after one engine fails and preserves other results | `PASS` | Verified in `tests/test_phase_b.py` / `tests/test_phase_e.py` and sequential independent executions on `sample-bridge.mp4`. |
| 21 | Fallback advances only on technical failure | `PASS` | Verified live `fallback` job (`5a6962e8-...`): `clips_kitty` failed `RESOURCE_PREFLIGHT_FAILED` (`UNAVAILABLE`) -> `fixture` automatically executed and finished `SUCCEEDED`. |
| 22 | Shadow exposes primary results before shadow completion | `PASS` | Verified live `shadow` job (`bb949254-...`): `fixture` `primary_finished_at` `19:22:31.455559+00:00` with `primary_status: "SUCCEEDED"` prior to `clips_kitty` shadow completion at `19:26:07.763964+00:00`. |
| 23 | Playable clips pass FFprobe and full decode validation | `PASS` | Verified live FFprobe stream check + `ffmpeg.exe -v error -i <clip> -f null -` exit code `0` (`""` stderr) on all 4 generated compare clips plus publication `ffprobe`/`decode` stages in `processes.jsonl`. |
| 24 | FFmpeg validation has timeout and thread limits | `PASS` | Runner invokes `ffmpeg` with explicit `-threads 2` and `decode_timeout_seconds` (`120s`) observed in `processes.jsonl` and `tests/test_phase_a.py` / `tests/test_phase_b.py`. |
| 25 | Valid clips are retained regardless of editorial quality | `PASS` | Verified in DB/API clip listing and evaluation separation (`PUT /api/v1/clips/{id}/evaluation` with `decision="rejected"` retains clip in job/source views). |
| 26 | User can browse and play clips; manual evaluations optional | `PASS` | Verified `GET /`, `/assets/sources.js`, `/assets/compare.js`, `/api/v1/sources/{id}/candidate-groups`, clip media streaming, and optional evaluation updates. |
| 27 | Server computes weighted score for every complete manual evaluation | `PASS` | Verified `PUT /api/v1/clips/{id}/evaluation`: complete 6-criterion payload -> `weighted_score: 7.6`; partial payload -> `weighted_score: null`. |
| 28 | Normal and blind evaluations remain separate | `PASS` | Verified blind `decision="rejected"`, `weighted_score=5.0` did not overwrite clip's normal `decision="selected"`, `weighted_score=7.6`. |
| 29 | Blind media access does not leak engine identity | `PASS` | Verified `ACTIVE` session items omit `engine_key` and `clip_id`, serve opaque `/media/blind-reviews/{session_id}/items/{label}` (`206`), reveal identity on `POST .../reveal`, and return `404` post-reveal. |
| 30 | Media serving is path-confined and supports byte ranges | `PASS` | `confined_file` + `same_open_file` + HTTP `Range: bytes=0-1023` verified live (`206 Partial Content`, exact `Content-Range`) for both normal and blind media routes. |
| 31 | Windows atomic publication has bounded retry behaviour | `PASS` | `replace_retry_attempts` / `replace_retry_delay_ms` (`app/settings.py` & `app/intake.py` / `app/clips.py`) verified by `tests/test_phase_b.py` and live clip publication. |
| 32 | Storage and memory preflight run before heavyweight engine execution | `PASS` | Verified both strict default failure (`RESOURCE_PREFLIGHT_FAILED`: C: `1768218624 < 2147483648`, avail RAM `931123200 < 1073741824`) and explicit workstation pass (`unmet: []`). |
| 33 | Cancellation/shutdown reconcile owned child processes | `PASS` | Verified `active_processes: 0` across all `processes.jsonl` `"cleaned"` entries (`clips_kitty`: `9/9`, `openshorts`: `3/3`, cancelled `openshorts`: `1/1` cleaned) and clean `app.operations stop` exit `0`. |
| 34 | Native local path requires no paid API, cloud subscription, PostgreSQL, Redis or distributed infrastructure | `PASS` | Entire integrated workflow ran on local FastAPI + SQLite + filesystem + local `llama-server`/Whisper/YOLO with zero cloud keys or external databases. |
| 35 | Automatic evaluator execution, automatic editorial scores and automatic clip ranking remain disabled | `PASS` | Verified codebase and UI/API routes contain zero automatic evaluator inference, automatic editorial scoring, or clip ranking; calibration tests remain offline tools only. |
| B2 | Roadmap Section 10: Asynchronous YouTube ingestion persists safely | `PASS` | Startup `verify_yt_dlp` passed (`yt-dlp.exe`), disallowed host rejected (`422`), `POST /api/v1/sources/youtube` queued (`202`), `cancel` transitioned cleanly to `CANCELLED`; download/restart covered by `tests/test_phase_b2.py`. |

## 4. Automated Test & Static Check Results

Run after all code, UI, test, and `654e95c` evidence edits (against application code identical to `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`):

- `node --check app/ui/sources.js` -> exit `0`
- `node --check app/ui/compare.js` -> exit `0`
- `.venv\Scripts\python.exe -m compileall -q app tests` -> exit `0`
- `pytest -v tests/` (with `CLIPPINGS_TEST_FFPROBE`, `CLIPPINGS_TEST_FFMPEG`, and `CLIPPINGS_TEST_YT_DLP` configured) -> **`92 passed, 0 failed, 0 skipped`** (`175.56s`, `1` pre-existing Starlette deprecation warning)

## 5. Host Resource Preflight Note

On the verification host, system drive `C:` had `~1.65 GiB` (`1,768,218,624` bytes) free and available RAM fluctuated near `~0.87–1.00 GiB`. Using the strict shipped defaults (`minimum_system_free_bytes: 2147483648`, `minimum_available_memory_bytes: 1073741824`) intentionally failed heavyweight preflight (`RESOURCE_PREFLIGHT_FAILED` -> `UNAVAILABLE`, triggering automatic fallback to `fixture`). Configuring explicit workstation limits (`minimum_system_free_bytes: 1073741824`, `minimum_available_memory_bytes: 536870912`) allowed real pinned Clips Kitty and OpenShorts to execute cleanly end-to-end on D:.
