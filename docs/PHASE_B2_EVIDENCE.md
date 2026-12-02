# Phase B2 implementation evidence

**Determination requested:** Independently validate Phase B2 (Asynchronous YouTube ingestion) and decide whether it meets the roadmap acceptance gate.

## Repository and revision

- Repository `jaig10/clippings`, branch `main`.
- Accepted Phase B ancestor `3290413650e6ffd5d640780c85a51aca76a6e09c` (closure recorded at `c320dd6`).
- Initial Phase B2 commit `cec92fb4f5f04389701cb5817d20b02e1a4c57e1`; P1/P2 crash/child-cleanup commit `58584d8ff5c2c385ec3c6dacb3d055aecde6656f`; `youtube_download` contract fix `37a963b3a456442ca5f55134d42a0842b194c39f`; migration `004` upgrade remediation in this revision.
- No Phase C, D, E, or F engine adapter or evaluation work was started.

## Implemented behavior

- **Migrations & schema (`003_source_ingestions.sql`, `004_youtube_download_source_type.sql`):**
  - `003_source_ingestions.sql` adds `source_ingestions` with durable status (`QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `INTERRUPTED`), canonical `source_url`, `youtube_video_id`, `category`, `temporary_path`, `source_id`, timestamps, lease fencing columns, idempotency key index, and active-URL uniqueness (`WHERE status IN ('QUEUED', 'RUNNING')`).
  - `004_youtube_download_source_type.sql` safely rebuilds `sources` (with `PRAGMA foreign_keys=OFF` outside transaction and `PRAGMA foreign_key_check` before commit) so `source_type` permits `('upload', 'local_file', 'youtube_download')`, migrates any pre-existing `'youtube'` rows to `'youtube_download'`, preserves existing rows/metadata/indexes/`source_id` foreign keys across `processing_jobs`, `clips`, and `source_ingestions`, and advances `PRAGMA user_version` to `4` so both fresh databases and existing v3 databases upgrade cleanly.
- **YouTube URL validation & ingestion API (`app/youtube.py`, `app/ingestion_api.py`, `app/main.py`):**
  - `POST /api/v1/sources/youtube` (`202 Accepted`) validates `https` scheme, allowed YouTube hosts (`youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com`, `youtu.be`, `www.youtu.be`), and 11-character video ID (`/watch?v=`, `/shorts/`, `/live/`, `/embed/`, `youtu.be/<id>`), canonicalizing to `https://www.youtube.com/watch?v=<id>`.
  - Enforces `Idempotency-Key` replay / `409 IDEMPOTENCY_CONFLICT`, active duplicate protection (`409 ACTIVE_INGESTION_EXISTS`), and `503 MEDIA_TOOL_UNAVAILABLE` when `yt_dlp_path` is not configured.
  - Exposes `GET /api/v1/source-ingestions`, `GET /api/v1/source-ingestions/{ingestion_id}`, and `POST /api/v1/source-ingestions/{ingestion_id}/cancel` (`202 Accepted`, persisting `cancel_requested_at` only).
- **Single-Runner queue, crash-atomic finalization & bounded `yt-dlp` execution (`app/queue.py`, `app/runner.py`, `app/intake.py`):**
  - `Queue.claim_next()` claims the oldest `QUEUED` work FIFO across `processing_jobs` and `source_ingestions` under the single `runner_lease` and `.runner.lock`, so ingestion and processing jobs never execute concurrently.
  - `Runner.execute_ingestion()` runs `yt-dlp` via `run_owned()` (Win32 Job Object containment + `processes.jsonl` receipts + `cancel-watcher` polling), stream-stages downloaded bytes with incremental SHA-256 and `max_upload_bytes` bounds, runs `ffprobe` via `run_owned()`, writes an ingestion-scoped `publication.json` receipt, atomically commits source registration/deduplication and `source_ingestions -> SUCCEEDED` inside one fenced transaction (`Queue.finalize_ingestion()`, with `reject_cancel=False` once crossing the finalization boundary), and cleans temporary download files while retaining `logs/`.
  - `Runner.recover()` scans `ingestions/*/logs/processes.jsonl` alongside job process journals, confirms prior processes exited, reconciles interrupted `RUNNING` ingestions against valid `publication.json` receipts (verifying confinement, `ingestion_id`, `source_url`, `size_bytes`, and file SHA-256 without guessing on ambiguous/corrupted receipts and only deleting unused duplicate files when `winner["id"] != source_values["id"]`), and cleans stale `tmp/` artifacts.
  - `sanitize_yt_dlp_error()` redacts `googlevideo.com` signed URLs from stderr diagnostics, and `--no-config` avoids leaking user cookies or headers.
- **Minimal UI (`app/ui/index.html`, `app/ui/sources.js`, `app/ui/style.css`):** Adds a YouTube URL queue form and live-polling download status list with Cancel buttons under Sources.

## Changed files

| Files | Purpose |
| --- | --- |
| `app/migrations/003_source_ingestions.sql`, `app/migrations/004_youtube_download_source_type.sql`, `app/database.py` | Add `source_ingestions` in v3, upgrade `sources.source_type` to `'youtube_download'` (converting any legacy `'youtube'` rows) in v4, and run migrations with `PRAGMA foreign_key_check`. |
| `app/youtube.py`, `app/ingestion_api.py`, `app/main.py` | Validate/canonicalize YouTube URLs, verify configured `yt-dlp`, mount `/api/v1/sources/youtube` + `/api/v1/source-ingestions*`, and read/write `publication.json` receipts. |
| `app/queue.py`, `app/runner.py`, `app/intake.py` | Share single-Runner FIFO claiming, atomic fenced `finalize_ingestion`, receipt recovery (`reconcile_ingestion_from_receipt`), `run_owned` supervision, and startup reconciliation. |
| `app/settings.py`, `config/settings.example.yaml` | Add optional `yt_dlp_path`, `yt_dlp_timeout_seconds`, and `yt_dlp_socket_timeout_seconds` settings and env overrides. |
| `app/ui/index.html`, `app/ui/sources.js`, `app/ui/style.css` | Add YouTube URL submission form and live ingestion status/cancel list. |
| `tests/test_phase_a.py`, `tests/test_phase_b.py`, `tests/test_phase_b2.py` | Update schema v4 / route expectations and add focused Phase B2, P1/P2, and v3->v4 upgrade regression tests. |
| `docs/PHASE_B2_EVIDENCE.md` | Record Phase B2 implementation and validation evidence for review. |

## Verification performed

```powershell
node --check app/ui/sources.js
& ./.venv/Scripts/python.exe -m compileall -q app tests
$env:CLIPPINGS_TEST_FFMPEG = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe'
$env:CLIPPINGS_TEST_FFPROBE = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m pytest -v tests/test_phase_a.py tests/test_phase_b.py tests/test_phase_b2.py
```

- `node --check app/ui/sources.js`: exited `0`.
- `compileall -q app tests`: exited `0`.
- `pytest`: **33 passed**, 0 failed in `84.09 s` (with 1 pre-existing Starlette `httpx` deprecation warning).
- Covered Phase B2 behaviors: Phase B (`user_version=2`) to v4 migration preserving foreign keys; existing v3 (`001+002+003` with old `'youtube'` check constraint and representative `'upload'`, `'local_file'`, `'youtube'` sources plus referencing `processing_jobs` and `source_ingestions` rows) to v4 upgrade preserving all rows/indexes/foreign keys, allowing `'youtube_download'`, and rejecting `'youtube'`; URL validation/canonicalization; `503` unconfigured `yt-dlp`; real `yt-dlp.exe --version` verification (`D:/ai/phase1-clippings-20261201/open-env/Scripts/yt-dlp.exe`); `202` queueing, idempotency replay/conflict, and active duplicate `409`; end-to-end download -> SHA-256 -> real FFprobe -> atomic source registration (`source_type="youtube_download"` in DB, API, and `source.json` sidecar) -> SHA-256 deduplication across distinct YouTube URLs; sequential single-Runner execution alongside a processing job; live mid-download cancellation and queued cancellation with Win32 Job Object `active_processes == 0`; timeout (`TIMEOUT`), signed URL redaction in stderr (`<redacted-media-url>`), P1 crash recovery after source registration & SHA-256 dedup + finalization cancellation race + pre-DB-registration receipt recovery persisting `youtube_download` + obsolete `source_type="youtube"` receipt rejection + corrupted receipt retention, and P2 hard-kill of a parent Runner with a live `yt-dlp` child (`active` -> `killed` -> `INTERRUPTED`, stale `tmp/` cleaned, `processes.jsonl` preserved, follow-up ingestion succeeded as `youtube_download`).

## Live multi-process runtime checks

1. **Live API + Runner startup with real `yt-dlp.exe` (`127.0.0.1:18082`):**
   - `python -m app.operations start` launched separate API and Runner OS processes; `GET /api/v1/health` returned `{"status":"ok","database":"ok","schema_version":3}` (initial baseline before migration 004); `GET /` rendered the YouTube form and ingestion status list; `POST /api/v1/sources/youtube` with disallowed host returned HTTP `422`; `python -m app.operations stop` exited `0`, `start` exited `0`, and removed the `operations/current` marker.
2. **Live multi-process YouTube ingestion E2E (`127.0.0.1:18083`, re-verified after migration 004):**
   - With `app` and `app.runner` running as separate OS processes using a local `yt-dlp.cmd` wrapper serving a real FFmpeg-generated `2.0s` MP4 (`96x64` MPEG-4), `GET /api/v1/health` returned `{"status":"ok","database":"ok","schema_version":4}`, `POST /api/v1/sources/youtube` returned `202`, the Runner completed `yt_dlp` and `ffprobe` stages (`processes.jsonl` confirmed `active_processes == 0` for both), registered `source_type="youtube_download"` with matching SHA-256 (`5179683050914f630be5a3e4aed62b89188e0afcc1563b1a87587688fd2b41c9`), cleaned `ingestions/<id>/tmp`, and `PRAGMA integrity_check` returned `ok`.

## Known limitations

- Automated and live end-to-end download checks used local `yt-dlp` command wrappers returning real FFmpeg-generated MP4 files rather than fetching live public YouTube videos over the internet, while `verify_yt_dlp()` verified the real installed `yt-dlp.exe` binary (`2026.11.23`).
- `docs/IMPLEMENTATION_ROADMAP.md` Section 4 ledger remains unchanged pending independent review and explicit acceptance.
