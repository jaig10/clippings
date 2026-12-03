# Low-Level Design (LLD)

## YouTube Shorts Clipping & Evaluation Platform

**Version:** 0.2.1

**Status:** APPROVED — Phase A authorized

**Parent architecture:** HLD v1.0.0 (ACCEPTED)

**Previous version:** LLD v0.2.0

**Baseline HEAD:** `931ea5118a236bf7c10bb929fe7596932d1167e7`

**Phase 1 evidence:** `4e5d37c4c84bea6507669cabb1d32a2f27ac370a`

**Approval:** [v0.2.1 closure decision](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b1037e5-f3a8-83ee-861c-9ec805161cf9)

**Target:** Native Windows 11 application; optional separately hosted Linux runtime for SupoClip

**Purpose:** Implementation-level design for the initial local-first release

---

# 1. Purpose and constraints

This document translates the accepted HLD into an implementation-oriented design, using the accepted Phase 1 engine evidence and the 2 December 2026 workstation inventory.

The application is a personal local-first tool. Keep it small:

- One Python/FastAPI modular monolith.
- One local background Runner.
- SQLite for application metadata and durable job state.
- Local filesystem for source videos, outputs, and logs.
- Replaceable engine adapters.
- FFmpeg and FFprobe for shared media validation.
- A minimal browser UI served by FastAPI.

Do not introduce PostgreSQL, Redis, Celery, Kubernetes, distributed workers, a cloud control plane, or a separate frontend application.

## 1.1 Core invariants

1. Acquire or register a source once and reuse the same source bytes for all engines in a comparison.
2. Track each engine execution independently.
3. Compare mode continues after an individual engine failure.
4. Fallback is triggered only by technical failure, never editorial quality.
5. Preserve every technically valid clip, including editorially weak clips.
6. Preserve raw engine output, execution snapshots, and useful logs.
7. Historical execution configuration and version snapshots are immutable.
8. One active job and one active engine execution at a time initially.
9. An unavailable optional engine must not block other engines.
10. SupoClip is an optional Linux-backed adapter, not a local Windows dependency.
11. The application orchestrates existing engines; it does not rebuild their clipping logic.
12. No automatic publishing or automatic engine ranking/routing in the initial release.
13. Technical validity and editorial quality are separate concepts.
14. The Runner is the only owner of engine execution progression.
15. The API must remain responsive while media processing and engine execution occur.

## 1.2 Out of scope

- YouTube publishing and Analytics integration.
- Automatic engine ranking or automatic routing based on historical scores.
- Automatic evaluator inference, automatic editorial scoring and automatic clip ranking in the initial release.
- Multi-user support.
- Public remote access.
- Distributed workers.
- Cloud deployment of the main application.
- Advanced media-quality scoring.
- Automatic deletion of weak clips.
- Native Windows SupoClip porting.
- Unqualified full API/cloud deployments of the engines.
- Asynchronous YouTube ingestion in the initial source-management milestone (Phase A). The initial release includes the accepted Phase B2 workflow.

## 1.3 Development philosophy

Prefer practical, verifiable functionality over theoretical completeness.

- Implement incrementally.
- Reuse existing engine capabilities.
- Do not create speculative abstractions.
- Do not require TDD for every change.
- Use focused tests and actual runtime validation where appropriate.
- Do not repeat expensive full-engine tests after unrelated small changes.
- Keep the application in a working state throughout implementation.

---

# 2. Phase 1 evidence and implementation decisions

| Engine | Accepted evidence | Initial integration | Limitations |
| --- | --- | --- | --- |
| Clips Kitty | Native Windows CPU API/local-model smoke produced a valid vertical clip; loopback API observed at port 8765 | Local API adapter with explicit service/model lifecycle ownership | Synthetic source only; exact launch, API and cancellation contract must be confirmed |
| OpenShorts | Native Windows CPU CLI port passed external-transcript and local-ASR runs; cancellation trials cleaned up the process tree | One-shot local CLI adapter using the reviewed Windows patch on the pinned upstream base | Only bounded local-MP4 CPU profile qualified; full API/cloud workflows not qualified |
| SupoClip | One CPU-only Linux Compose task produced a valid clip | Optional remote Linux adapter | Native Windows, cancellation, multi-job, restart and repeat performance not qualified |

## 2.1 Pinned revisions

- Clips Kitty tested revision: `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`
- OpenShorts upstream base: `28be61e92f478393bf387108ba88b9c491bb66f2`
- OpenShorts reviewed port commit recorded in the current LLD: `3200a8690526e22640950bb9ad450ee8e1263762`
- OpenShorts patch: `patches/openshorts-windows-cli.patch`
- SupoClip upstream revision: `0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53`

Do not silently track upstream `main`.

Engine upgrades are deliberate changes requiring a new smoke test.

The OpenShorts managed checkout must:

1. Verify the exact upstream base.
2. Verify the reviewed patch SHA-256.
3. Apply the patch cleanly.
4. Verify the resulting checkout.
5. Fail closed if any verification differs.

**Provenance clarification:** Before OpenShorts adapter implementation, reconcile the reviewed port commit recorded above against the other Phase 1 implementation/commit references, including the earlier `efef9bf7c08300c65957bada366b99cdd178a117` reference. The implementation must not assume these are interchangeable. The exact tested patch, base, resulting tree and SHA-256 must be established from repository evidence.

## 2.2 Workstation implications

The 2 December 2026 inventory records:

| Resource | Observed |
| --- | --- |
| OS | Windows 11 Home Single Language |
| CPU | Intel i5-10210U, 4 cores / 8 logical processors |
| Physical RAM | Approximately 7.76 GiB |
| Free RAM at capture | Approximately 1.25 GiB |
| C: free space | Approximately 8.79 GiB |
| D: free space | Approximately 202.73 GiB |

Consequences:

- Default application data, source videos, engine checkouts, model/cache data, scratch and outputs to configurable D: storage.
- Configure explicit FFmpeg, FFprobe, yt-dlp, Python interpreter and model paths.
- Do not assume these tools are available on system PATH.
- Keep CPU-first sequential execution.
- Keep `max_concurrent_jobs = 1` and `max_concurrent_engines = 1`.
- Do not leave model servers or heavyweight engine processes resident unless explicitly configured.
- Treat inventory values as a dated snapshot, not a guaranteed capacity baseline.
- Docker daemon was unreachable and WSL2 was not installed. Neither is required for the native Windows path.

---

# 3. Runtime topology and repository layout

## 3.1 Application processes

Run two application-owned processes.

**API process**

- FastAPI.
- Browser UI.
- Request validation.
- Database reads and API-owned writes.
- Source-management endpoints.
- Job creation.
- Cancellation requests.
- Result and media retrieval.

**Runner process**

- Claims durable jobs from SQLite.
- Owns execution progression.
- Invokes engine adapters.
- Supervises engine processes and remote tasks.
- Handles cancellation.
- Persists execution and job state.
- Performs restart reconciliation.

Long-running engine operations must never execute inside HTTP request handlers.

Run the API and Runner separately. Do not use development auto-reload for normal local operation.

A PowerShell startup script may launch both processes.

The Runner must acquire a single-instance lease. A second Runner must exit with a clear diagnostic rather than compete for work.

## 3.2 Logical repository structure

Create modules incrementally. Do not create empty packages pre-emptively.


~~~text
app/
  api/
    routes/
  core/
    config/
    errors/
    logging/
  sources/
    ingestion/
    probing/
  jobs/
    runner/
    orchestration/
    state/
  engines/
    adapters/
    registry/
    process/
  clips/
    normalization/
    validation/
    media/
  evaluation/
  storage/
    database/
    models/
    repositories/
  ui/
  main.py

scripts/
  start.ps1
  stop.ps1

config/
  settings.example.yaml

data/                       # ignored by Git

docs/
  HLD.md
  LLD.md
  implementation-plan.md

tests/
~~~

Serve a minimal HTML/JavaScript UI from FastAPI. A separate frontend build system is not required initially.

---

# 4. Configuration

Use one YAML settings file with environment-variable overrides for secrets and machine-specific values.

Validate configuration at startup. Never commit API tokens or machine-specific private paths.

## 4.1 Example configuration

The following is an illustrative configuration shape. Actual paths and commands must be verified during implementation.


~~~yaml
app:
  host: 127.0.0.1
  port: 8080
  data_dir: D:/youtube-clippings/data
  log_level: INFO
runtime:
  max_concurrent_jobs: 1
  max_concurrent_engines: 1
  poll_seconds: 1
  runner_heartbeat_seconds: 5
  runner_lease_seconds: 30
  graceful_shutdown_seconds: 15
  cancellation_poll_seconds: 2
  cancellation_grace_seconds: 15
  resume_reconciliation_grace_seconds: 30
storage:
  minimum_system_free_bytes: 2147483648
  minimum_available_memory_bytes: 1073741824
  upload_chunk_bytes: 8388608
  allowed_import_roots:
  - D:/Videos
  - D:/Media
  minimum_free_space_gib: 10
  replace_retry_attempts: 5
  replace_retry_delay_ms: 150
media:
  ffmpeg_path: D:/tools/ffmpeg/bin/ffmpeg.exe
  ffprobe_path: D:/tools/ffmpeg/bin/ffprobe.exe
  yt_dlp_path: D:/tools/yt-dlp.exe
  yt_dlp_timeout_seconds: 1800
  allowed_extensions:
  - mp4
  - mov
  - mkv
  - webm
  decode_timeout_seconds: 120
  decode_threads: 2
  silence_warning_threshold_db: -80
engines:
  openshorts:
    enabled: true
    mode: local_cli
    checkout: D:/youtube-clippings/engines/openshorts
    python_path: D:/youtube-clippings/engines/openshorts/.venv/Scripts/python.exe
    launcher: D:/youtube-clippings/engines/openshorts/windows_cli.py
    upstream_base: 28be61e92f478393bf387108ba88b9c491bb66f2
    patch_path: D:/youtube-clippings/patches/openshorts-windows-cli.patch
    patch_sha256: C2AD8BEA34AC2458BAF7B0C0BE94DE310D5CCD185E3FF549438F52C0E749EED6
    timeout_seconds: 420
    port_commit: 3200a8690526e22640950bb9ad450ee8e1263762
  clips_kitty:
    enabled: true
    mode: local_api
    checkout: D:/youtube-clippings/engines/clips-studio
    python_path: D:/youtube-clippings/engines/clips-studio/.venv/Scripts/python.exe
    base_url: http://127.0.0.1:8765
    startup_timeout_seconds: 60
    job_timeout_seconds: 900
  supoclip:
    enabled: false
    mode: remote_api
    base_url: ''
    allow_insecure_http: false
    connect_timeout_seconds: 5
    job_timeout_seconds: 1800
    api_token_env: SUPOCLIP_API_TOKEN
uploads:
  max_upload_bytes: 21474836480
  stream_to_data_tmp: true
  spool_directory: D:/youtube-clippings/data/tmp
~~~

OpenShorts must remain unavailable if patch or revision verification fails.

Before FastAPI starts, the launcher creates the managed temporary directory and sets process-level `TEMP` and `TMP` to it. Temporary and final source paths must be on the same volume.

## 4.2 Configuration rules

- The example does not assert that these paths or launch commands already exist.
- Missing paths, wrong revisions, failed patch verification or failed health checks result in `UNAVAILABLE`.
- SupoClip remains disabled until a Linux endpoint is explicitly configured.
- Redact secrets from logs and execution snapshots.
- Prefer absolute executable and data paths.
- Validate configured import roots and data root at startup.
- Do not expose arbitrary configuration or environment values through API responses.

## 4.3 Storage preflight

Before launching an engine execution:

1. Inspect free space on the system drive.
2. Inspect free space on the configured data drive.
3. Inspect currently available physical memory.
4. Record the values in the execution diagnostic summary.
5. Compare against configured minimum thresholds.

If a configured minimum is not met, do not launch a heavyweight engine. Return a typed `RESOURCE_PREFLIGHT_FAILED` result with the observed values.

The example thresholds are initial conservative settings, not claims that they guarantee sufficient resources. They may be adjusted after observing actual workload requirements.

Preflight must also run before source ingestion. If free space on the data volume is below `storage.minimum_free_space_gib`, return `INSUFFICIENT_DISK_SPACE` and report available space.

---

# 5. Domain model

Use UUID string identifiers and UTC ISO-8601 timestamps.

Store durations and source offsets as finite, non-negative numeric seconds.

## 5.1 Source

Fields:

- `id`
- `original_name`
- `source_type` (`upload`, `local_file`, `youtube_download`)
- `source_reference`
- `stored_path`
- `sha256`
- `size_bytes`
- `duration_seconds`
- `width`
- `height`
- `has_video`
- `has_audio`
- `category`
- `created_at`

`category` is a user-selected or user-confirmed classification.

Initial values:

- `podcast`
- `gaming`
- `sports`
- `educational`
- `talking_head`
- `other`
- `unknown`

Category is used for comparison and later analysis. It must not be inferred automatically from a title or filename.

A processing job copies the source category into its request snapshot so historical comparisons remain stable if the source category is later edited.

SHA-256 identifies the actual source file bytes.

If identical content already exists, return the existing source record and discard the duplicate temporary copy by default. Do not silently replace a source file.

## 5.2 Source ingestion

The initial release supports synchronous, streamed source upload and controlled local-file registration.

The initial release also supports the accepted Phase B2 durable asynchronous YouTube URL ingestion workflow.

No endpoint may claim to queue a YouTube download unless the queue, status model, cancellation and recovery behaviour exist.

The `source_ingestions` table records:

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `status` | `QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `INTERRUPTED` |
| `source_url` | Validated YouTube URL |
| `youtube_video_id` | Resolved video ID, nullable |
| `temporary_path` | Managed temporary download path |
| `source_id` | Resulting source ID, nullable |
| `created_at` | Request time |
| `started_at` | Runner start |
| `finished_at` | Terminal time |
| `cancel_requested_at` | Cancellation request time |
| `error_code` | Typed error |
| `error_message` | Sanitized diagnostic |



The runner must process ingestion tasks sequentially under the same single-runner lease. It must not execute an ingestion and an engine job concurrently.

The Phase B2 API contract is:

`POST /api/v1/sources/youtube` → `202 Accepted`

Response includes `ingestion_id` and initial status. Add:

- `GET /api/v1/source-ingestions/{ingestion_id}`
- `POST /api/v1/source-ingestions/{ingestion_id}/cancel`

The endpoint must validate allowed YouTube URL schemes and hosts before queueing. The download, hashing, probing and source publication occur in the runner.

## 5.3 Processing job

Fields:

- `id`
- `source_id`
- `mode`
- `status`
- `category_snapshot`
- `requested_engines_json`
- `primary_engine`
- `fallback_order_json`
- `primary_status`
- `primary_finished_at`
- `created_at`
- `started_at`
- `finished_at`
- `cancel_requested_at`
- `cancelled_at`
- `runner_owner_uuid`
- `runner_lease_epoch`
- `idempotency_key`
- `request_fingerprint`
- `error_code`
- `error_message`
- `request_snapshot_json`

`primary_status` is populated for Shadow mode. It distinguishes primary-result readiness from overall job completion.

Add nullable self-referencing `parent_job_id` for retries. Persist the normalized `request_fingerprint` and optional client `idempotency_key`.

## 5.4 Engine execution

One row per engine attempt.

Fields:

- `id`
- `job_id`
- `engine_key`
- `role` (`primary`, `shadow`, `fallback`, `compare`)
- `attempt_number`
- `sequence_number`
- `status`
- `engine_version`
- `adapter_version`
- `immutable_config_snapshot_json`
- `transcript_source`
- `transcript_sha256`
- `started_at`
- `finished_at`
- `duration_seconds`
- `process_exit_code`
- `failure_class`
- `error_code`
- `error_message`
- `raw_output_path`
- `log_path`
- `resource_summary_json`
- `runner_owner_uuid`
- `runner_lease_epoch`

The snapshot records the resolved settings actually passed to the engine, engine revision, model/provider details where available, transcript provenance and relevant non-secret runtime paths.

Editing current configuration must not alter historical executions.

## 5.5 Clip

Fields:

- `id`
- `source_id`
- `job_id`
- `execution_id`
- `engine_key`
- `file_path`
- `sha256`
- `size_bytes`
- `source_start_seconds`
- `source_end_seconds`
- `duration_seconds`
- `width`
- `height`
- `fps`
- `video_codec`
- `audio_codec`
- `has_audio`
- `title`
- `description`
- `transcript_text`
- `validation_status`
- `validation_json`
- `raw_output_reference`
- `created_at`

Unknown metadata remains null. Never infer source timestamps from output duration or filenames.

Invalid artifacts remain in execution evidence but are not exposed as playable valid clips.

## 5.6 Evaluation

Optional manual evaluations must support more than one review context for a clip. Clip generation, browsing and comparison are available without evaluations. The server calculates the weighted score for complete manual evaluations. This rubric is for human review in the initial release.

Fields:

- `id`
- `clip_id`
- `blind_review_session_id` (nullable)
- `six optional 0–10 scores`
- `weighted_score`
- `decision` (`unreviewed`, `selected`, `rejected`, `maybe`)
- `notes`
- `reviewed_at`
- `rubric_version`

A normal evaluation has a null `blind_review_session_id`.

A blind evaluation references its blind review session.

Use database uniqueness rules to prevent duplicate evaluations for the same clip in the same review context while preserving separate normal and blind evaluations.

A blind review must not overwrite a normal evaluation or another session's evaluation.

Rubric weights:

| Criterion | Weight |
| --- | --- |
| Story/context completeness | 25% |
| Opening hook | 20% |
| Framing/speaker visibility | 20% |
| Caption accuracy | 15% |
| Ending/payoff | 10% |
| Editing effort | 10% |

`weighted_score` is always server-computed. It is never accepted from the client.

Recalculate it whenever a score is created or updated. Calculate only when all six scores are present. Missing values are not zero.

Decision is independent of score.

When a blind-review session is created:

- Existing normal evaluations are not deleted.
- Existing evaluations are not automatically copied into the blind session.
- The UI may flag that a candidate has a previous evaluation, without exposing its engine identity or previous score before reveal.
- A blind evaluation is a separate row linked to the blind-review session.
- The weighted score is computed server-side from the six criteria.
- The normal evaluation and blind evaluation remain separately queryable.

## 5.7 Blind review

Blind review is a presentation/session concern.

Store:

- Blind review session.
- Opaque per-session clip labels.
- Clip-to-label mapping.
- Session status and timestamps.
- Session-specific evaluations.

The API must omit engine identity until the user submits ratings for the session or explicitly ends/reveals it.

Do not rely on CSS-only hiding.

The normal clip ID and engine identity must not be exposed through blind-review media URLs, response metadata, filenames or headers.

Database provenance remains intact.

---

# 6. SQLite persistence

Use SQLAlchemy 2.x with SQLite.

Choose one migration approach in Phase A:

- Alembic, or
- A small versioned SQL migration runner.

Do not maintain both.

## 6.1 Minimum tables

- `sources`
- `processing_jobs`
- `engine_executions`
- `clips`
- `evaluations`
- `blind_review_sessions`
- `blind_review_items`
- `runner_lease`

Phase A initializes the `sources` table and migration bookkeeping. Phase B introduces jobs, executions, clips and the runner lease. Phase B2 introduces `source_ingestions`. Phase E introduces evaluation, blind-review and candidate grouping tables.

## 6.2 Indexes and constraints

Minimum indexes:

- `processing_jobs(status, created_at)`
- `engine_executions(job_id, sequence_number)`
- `engine_executions(status, started_at)`
- `clips(source_id, created_at)`
- `clips(job_id)`
- `clips(execution_id)`
- `evaluations(clip_id)`
- `blind_review_items(session_id, opaque_label)`

Constraints:

- Unique source SHA-256 where duplicate source registration is not intentionally allowed.
- Unique execution attempt number within its job/engine.
- Unique sequence number within its job.
- Unique evaluation per clip and review context.
- Unique non-null idempotency key.
- Unique opaque label within a blind review session.

The following indexes apply in the phases that introduce the respective tables.

~~~sql
CREATE UNIQUE INDEX uq_processing_jobs_idempotency_key
ON processing_jobs(idempotency_key)
WHERE idempotency_key IS NOT NULL;

CREATE UNIQUE INDEX uq_evaluations_normal_review
ON evaluations(clip_id)
WHERE blind_review_session_id IS NULL;

CREATE UNIQUE INDEX uq_evaluations_blind_review
ON evaluations(clip_id, blind_review_session_id)
WHERE blind_review_session_id IS NOT NULL;
~~~

Add `candidate_groups`:

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `source_id` | Source foreign key |
| `group_type` | `exact_duplicate` or `source_overlap` |
| `algorithm_version` | Grouping implementation version |
| `threshold` | IoU threshold, nullable for exact duplicates |
| `created_at` | Creation timestamp |

Add `candidate_group_members`:

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `group_id` | Group foreign key |
| `clip_id` | Clip foreign key |
| `membership_reason` | `same_sha256` or `interval_overlap` |
| `created_at` | Creation timestamp |

Constraints:

- Unique `(group_id, clip_id)`.
- A clip may belong to multiple groups if independently justified.
- Grouping never deletes, merges or overwrites clip records.
- Recomputing groups creates a new algorithm-version result or explicitly replaces only the grouping projection while retaining prior provenance.
- Group members must be reversible and traceable to the algorithm version and threshold used.

Use the existing IoU threshold of `0.50` for source-overlap grouping unless separately reviewed.

## 6.3 SQLite transaction strategy

Enable:

- WAL mode at initialization.
- `PRAGMA foreign_keys=ON` on every connection.
- A bounded `busy_timeout`, initially 5000 ms.
- Short transactions for claims and state transitions.

The SQLAlchemy 2.x / pysqlite configuration must explicitly address deferred transaction behaviour.

Required approach:

1. Disable sqlite3 implicit transaction management using the supported SQLAlchemy SQLite connection recipe (`isolation_level=None`).
2. Use explicit transaction boundaries.
3. Use `BEGIN IMMEDIATE` for critical write transactions, especially Runner job claims, lease acquisition and state transitions.
4. Use ordinary read transactions for read-only operations where appropriate.
5. Do not use a generic read-then-write deferred transaction for critical state changes.
6. Keep write transactions short.
7. Never hold a DB transaction while running an engine, polling HTTP, transferring media or invoking FFmpeg.
8. Do not share SQLAlchemy sessions across threads or processes.
9. Handle transient busy/locked errors with bounded retry.

Implementation must include a focused two-connection test that exercises the actual API/Runner write pattern and verifies that the chosen transaction configuration behaves as intended.

The application must explicitly control SQLite transaction beginnings.

Do not rely on Python `sqlite3`'s default deferred transaction behavior for runner claims or lease writes.

Use separate read and write session factories, sharing the same database file:

- Read engine: explicit transaction control with deferred `BEGIN`.
- Write engine: explicit transaction control with `BEGIN IMMEDIATE`.

Illustrative SQLAlchemy setup:

```python
from sqlalchemy import create_engine, event

read_engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 5.0},
)

write_engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 5.0},
)

def configure_sqlite(dbapi_connection, _connection_record):
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()

for engine in (read_engine, write_engine):
    event.listen(engine, "connect", configure_sqlite)

@event.listens_for(read_engine, "begin")
def begin_read(connection):
    connection.exec_driver_sql("BEGIN")

@event.listens_for(write_engine, "begin")
def begin_write(connection):
    connection.exec_driver_sql("BEGIN IMMEDIATE")
```

Use the write session factory for:

- Job claiming.
- Runner lease acquisition and renewal.
- State transitions.
- Cancellation request persistence.
- Execution and clip registration.
- Evaluation writes.
- Blind-review session mutations.

Use the read session factory for read-only API queries and polling.

Do not hold a write transaction while performing engine calls, hashing, FFmpeg decoding, file copies or HTTP operations.

WAL remains enabled during database initialization. The connection PRAGMAs must be applied to every connection.

## 6.4 Database backup

Back up through SQLite's backup API or after a safe checkpoint.

Do not copy only the live main DB file while WAL writes are active.

SQLite remains the source of truth for durable job state. An in-memory queue is never authoritative.

---

# 7. Filesystem layout and safety

Default root: `D:/youtube-clippings/data` (configurable).


~~~text
data/
  app.db

  sources/
    <source_id>/
      original.<ext>
      source.json

  jobs/
    <job_id>/
      request.json
      executions/
        <execution_id>/
          config.snapshot.json
          raw/
          logs/
          scratch/
          outputs/

  clips/
    <clip_id>.<ext>

  thumbnails/
  tmp/
  backups/
~~~

## 7.1 Filesystem rules

- Keep original source bytes unchanged.
- Isolate each execution's workspace.
- Use generated IDs for filenames.
- Never use untrusted titles as paths.
- Create temporary upload files under the configured D: data root.
- Create temporary clip files on the same filesystem as their final destination.
- Validate temporary output before publication.
- Never overwrite an existing clip.
- Preserve raw engine responses, snapshots and logs.
- Delete only known scratch paths after completion.
- Do not automatically delete sources, clips, raw output or logs in v1.
- Resolve and confine paths to configured data/engine roots.
- Reject path traversal and unexpected symlinks where relevant.
- Use subprocess argument arrays with `shell=False`.

## 7.2 Atomic publication

Use temporary-to-final publication:

1. Write the complete artifact to a temporary file.
2. Flush and close the file.
3. Validate the file.
4. Calculate SHA-256.
5. Publish using `os.replace()` on the same drive.
6. Persist the final metadata.

Windows may temporarily deny rename operations because of antivirus scanning or file-handle contention.

Implement bounded retries around `os.replace()` and scratch cleanup:

- Initial attempts: 5.
- Initial backoff: approximately 150 ms.
- Bounded retry only for expected transient Windows sharing/permission errors.
- Do not retry indefinitely.
- If publication still fails, retain the validated temporary artifact and report a typed publication failure.

Never silently overwrite an existing final clip.

Before ingesting a source or starting an engine execution, check free disk space on the volume containing `data_dir`.

If available free space is below `minimum_free_space_gib`, reject the operation with a typed `INSUFFICIENT_DISK_SPACE` diagnostic.

Do not estimate required free space from source duration alone. Where a reliable estimate is unavailable, use the configured safety threshold and show the available free space to the user.

All temporary and final files involved in an atomic publication must be on the same volume.

On Windows, `os.replace()` and scratch cleanup must use bounded retries for transient sharing violations or antivirus locks:

- Initial attempts: 5.
- Delay: 150 ms, bounded and configurable.
- Retry only transient access/sharing errors.
- Do not retry permanent invalid-path or permission configuration errors indefinitely.
- Record the final failure if all retries are exhausted.

A failed replacement must preserve the source temporary file and diagnostic evidence. Do not report a successful publication until the final path exists and its hash matches the expected hash.

## 7.3 Startup reconciliation

At startup, inspect:

- Temporary upload files.
- Published files without DB records.
- DB records whose files are missing.
- Execution workspaces from interrupted jobs.

Only reconcile automatically when the relationship is unambiguous. Otherwise retain the files and log the discrepancy for inspection.

---

# 8. Source ingestion and probing

## 8.1 Initial input methods

Initial release:

1. Browser upload (`POST /api/v1/sources/upload`).
2. Controlled local-file registration (`POST /api/v1/sources/register`).
3. Durable asynchronous YouTube URL ingestion via Phase B2 (`POST /api/v1/sources/youtube`, single-Runner `source_ingestions` queue, and cancellation/reconciliation contracts in Section 5.2).

## 8.2 Browser upload

Do not rely on the default Starlette `UploadFile` multipart spool for large video uploads.

The workstation has limited free space on C:. Default multipart spooling may use the system temporary directory before application code can move the upload.

Initial implementation should use a streamed request body:

- `POST /api/v1/sources/upload`
- Request body: raw video bytes (`application/octet-stream`).
- Filename and optional category supplied through validated headers or query parameters.
- Stream `request.stream()` into a unique temporary file under `data/tmp`.
- Enforce `max_upload_bytes` while streaming.
- Abort and remove the incomplete temporary file if the limit is exceeded.
- Never buffer the complete upload in application memory.
- Return a clear validation error for unsupported content or extension.

If multipart support is added later, its spool directory must be explicitly configured to a D: location before multipart parsing occurs.

The raw-stream upload is the required initial implementation.

The API must not first spool large multipart uploads to the operating system's default temporary directory.

The upload handler must stream incoming request chunks directly into a unique temporary file beneath `data_dir/tmp`, enforcing the configured byte limit while streaming.

Requirements:

1. Do not use a default `UploadFile` spool configuration that can silently write large uploads to C:.
2. Do not buffer the entire uploaded video in memory.
3. Create the temporary file on the same volume as the final source destination.
4. Calculate SHA-256 incrementally while streaming, or in a bounded-memory pass after the stream is complete.
5. Reject an upload that exceeds `max_upload_bytes`.
6. Remove incomplete temporary files after a confirmed request failure.
7. Preserve sufficient diagnostic evidence when cleanup fails.
8. Run FFprobe only after the complete upload has been written and closed.
9. Publish the source through the existing atomic-write procedure.
10. Return a source record only after successful registration.

## 8.3 Local-file registration

Local-file registration must:

1. Accept only a path under a configured `allowed_import_roots` entry.
2. Resolve the canonical path.
3. Reject traversal and disallowed symlink escapes.
4. Verify that the file exists and is readable.
5. Copy it into the application-managed source store.
6. Never use the caller-supplied path directly as an engine input after registration.

Local registration is intended for the local loopback UI, not arbitrary remote clients.

`POST /api/v1/sources/register` may register a path only if:

- Its resolved path is beneath one of the configured `allowed_import_roots`.
- It is a regular readable file.
- It is not a directory, device, network share or unsupported symlink target.
- Its extension and size meet the configured media rules.
- The resolved path is rechecked immediately before reading to reduce path replacement races.

Do not interpret an arbitrary client-supplied path as permission to read any location on the workstation.

The application copies the accepted source into its managed source directory. It does not retain a mutable reference to the user's original file as its canonical source.

Typed failure/error codes for this and later operations are listed in Section 12.4, including `ALREADY_PROCESSED`, `INSUFFICIENT_DISK_SPACE` and `MEDIA_VALIDATION_TIMEOUT`.

## 8.4 Common ingestion flow

1. Validate extension and configured size limit.
2. Perform storage preflight.
3. Stream/copy to a unique temporary path under `data/tmp`.
4. Calculate SHA-256 while copying where practical.
5. Run configured FFprobe.
6. Require a readable video stream and positive duration.
7. Extract width, height, codecs, frame rate and audio presence.
8. Atomically move to `sources/<source_id>/original.<ext>`.
9. Insert source metadata in SQLite.
10. If the hash already exists, discard the duplicate temporary copy and return the existing source.

If DB persistence fails after file publication, retain enough information to reconcile the orphan at startup. Do not delete the only copy.

## 8.5 Future YouTube ingestion

When introduced, yt-dlp ingestion must be an asynchronous Runner-owned workflow.

It must have:

- Durable ingestion record.
- Explicit lifecycle status.
- Configured timeout.
- Bounded logs.
- Cancellation request.
- Restart reconciliation.
- Duplicate SHA-256 handling.
- Source registration after download and probing.

Do not execute yt-dlp downloads inside HTTP request handlers.

Never pass arbitrary user URLs directly to FFmpeg.

Store canonical video ID/source URL separately from signed media URLs. Never log cookies or authorization headers.

---

# 9. Engine adapter contract

Use a small common asynchronous interface.

Blocking SDK/HTTP operations may run in a worker thread, but subprocess lifecycle and cancellation must be explicitly supervised.

## 9.1 Conceptual contract


~~~python
class EngineAdapter(Protocol):
    key: str

    async def check_available(self) -> EngineAvailability: ...

    async def prepare(
        self,
        context: ExecutionContext
    ) -> PreparedEngine: ...

    async def execute(
        self,
        context: ExecutionContext,
        prepared: PreparedEngine
    ) -> EngineRunResult: ...

    async def cancel(
        self,
        context: ExecutionContext,
        prepared: PreparedEngine | None
    ) -> CancelResult: ...

    async def cleanup(
        self,
        context: ExecutionContext,
        prepared: PreparedEngine | None
    ) -> CleanupResult: ...
~~~

The `prepared` argument is intentionally passed to `cancel()` so adapters can use their prepared process/task handles without relying on hidden mutable process maps.

## 9.2 Execution context

ExecutionContext contains:

- Source ID/path/hash/probe metadata.
- Job and execution IDs.
- Execution role.
- Isolated workspace paths.
- Resolved engine config.
- Timeout/deadline.
- Optional transcript artifact and provenance.
- Cancellation token.
- Runner owner UUID and lease epoch.
- Logger.

The source is read-only to adapters.

If an engine requires a copy or specific filename, create it in the execution workspace and record its hash.

## 9.3 Cancellation contract

The Runner owns the cancellation token.

The token must be observable while `execute()` is running.

A cancellation watcher in the Runner polls `processing_jobs.cancel_requested_at` every 1–2 seconds while an execution is active.

When cancellation is detected:

1. Set the in-memory cancellation token.
2. Invoke `adapter.cancel(context, prepared)`.
3. Request engine-native cancellation if supported.
4. Allow a bounded grace period.
5. Terminate owned process trees if required.
6. Verify cleanup where possible.
7. Reconcile already-created outputs.

The cancellation watcher must run independently of the blocking engine execution path.

Cancellation must not depend on the engine returning voluntarily.

## 9.4 Engine result

EngineRunResult contains:

- Engine identity/version.
- Process or remote task IDs.
- Start/end timestamps and duration.
- Terminal status and failure class.
- Output artifact descriptors.
- Raw response/log references.
- Cleanup outcome.

Partial valid outputs may accompany a failed execution and must be preserved.

## 9.5 Availability states

- `AVAILABLE`: configured and health-checked.
- `UNAVAILABLE`: missing path/configuration, wrong revision, endpoint unreachable or failed health check.
- `DISABLED`: intentionally disabled.
- `DEGRADED`: usable but an optional capability is missing.

Compare mode records unavailable/skipped executions and continues with remaining engines.

## 9.6 Transcript provenance

A normalized transcript artifact records:

- Segments with source time offsets.
- Text.
- Language if known.
- Origin (user, engine ASR or application ASR).
- Model/version.
- SHA-256.

Phase 1 does not prove all three engines accept the same transcript format.

Therefore:

- OpenShorts: use tested external transcript input when available; otherwise use its tested local-ASR path. Record which.
- Clips Kitty: record transcript produced/consumed by the pinned profile. Shared transcript injection is capability-dependent and must be verified.
- SupoClip: Phase 1C used its own local Whisper transcription; treat as engine-owned unless a supported external input is proven.

Never claim a fair same-transcript comparison unless identical transcript content and timing were actually supplied.

Show transcript provenance in results.

---

# 10. Engine-specific integration

## 10.1 Clips Kitty — local API

- Use only the Phase 1-qualified local CPU profile initially.
- Observed API address: loopback `127.0.0.1:8765`.
- Keep configurable and loopback-only by default.
- Reinspect the pinned checkout before coding.
- Confirm exact startup command, health route, task submission/polling/cancellation routes, output retrieval and shutdown behaviour.
- Adapter checks health before submission.
- If adapter-managed, launch with explicit working directory/environment, capture logs and track the process tree.
- If externally managed, never terminate it.
- Record whether the service was already running or launched by the application.
- Model bridge/server lifecycle is separate from API lifecycle.
- Stop private model processes after execution unless an explicitly approved keep-warm option is added.
- Detect port conflicts.
- Do not silently bind to all interfaces or select an unconfigured port.
- On cancellation/timeout, request native cancellation if supported, then terminate owned processes and verify cleanup.

### Milestone gate

Split integration into:

**Phase C — Contract verification**

Produce a concise contract verification memo from pinned commit `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`.

Confirm:

- Startup.
- Health check.
- Task submission.
- Task polling.
- Cancellation.
- Output retrieval.
- Shutdown.
- Service ownership.
- Model lifecycle.

**Phase C — Adapter implementation**

Implement only after 4a establishes the actual contract.

Do not invent endpoints or assume the API behaves like another engine.

A Clips Kitty submission may resolve to an already-indexed source and return a null job ID.

The adapter must not interpret that response as proof that a new execution occurred.

At the beginning of Phase C, verify the pinned checkout's behavior for a second run on an already-indexed source.

Until verified, the adapter must:

1. Resolve the existing source registration.
2. Inspect any existing job and clip inventory.
3. Distinguish cached results from a newly executed run.
4. Never associate stale clips with a new execution as if freshly generated.
5. Return an explicit `ALREADY_PROCESSED` or `ENGINE_API_ERROR` outcome if a fresh run cannot be requested safely.

If the pinned engine supports a fresh-run option or cache invalidation mechanism, document and test the exact mechanism before using it.

Do not delete an engine's cache blindly.

## 10.2 OpenShorts — native Windows CLI

- Use the reviewed bounded Windows CLI profile.
- Do not use an unqualified full API/cloud deployment.
- Create an isolated checkout from exact upstream base `28be61e92f478393bf387108ba88b9c491bb66f2`.
- Verify the reviewed patch SHA-256.
- Apply the patch and verify the resulting tree/commit.
- Invoke the configured Python interpreter explicitly.
- Do not rely on system Python or ambient PATH.
- Pass source path, fresh output directory, media tool paths, model paths and transcript/ASR options using argument arrays.
- Use CPU mode and one clip worker initially.
- Initial overall deadline: 420 seconds.
- Make configurable but do not increase without evidence.
- Use the reviewed launcher-managed llama.cpp server and Windows Job Object lifecycle.
- Do not spawn an untracked model server from the application.
- An unreadable supplied transcript is a hard failure.
- Record external-transcript vs local-ASR mode.
- A successful process exit is not enough: discover outputs, validate them and register clips.
- Cancellation must stop the owned launcher/process tree and verify no descendant/provider listener remains.
- Every retry uses a fresh output directory.
- Preserve previous artifacts.

The accepted smoke produced a 25.1-second 1080×1920 H.264/AAC clip from synthetic input. This establishes narrow technical feasibility, not editorial quality or all OpenShorts features.

OpenShorts is provisioned once, outside normal job execution.

The application must not clone, patch or reinstall the engine on every job.

The provisioning procedure:

1. Clone or acquire the pinned upstream repository once.
2. Check out the specified upstream base revision.
3. Apply the reviewed Windows patch using the configured `patch_path`.
4. Verify the expected resulting revision and patch contents.
5. Create the engine virtual environment and install the pinned dependencies.
6. Record the provisioning result.
7. Keep the checkout stable for normal executions.

Before every execution, verify:

- Expected upstream base provenance.
- Expected patched commit.
- Patch SHA-256.
- Clean working tree, excluding explicitly permitted runtime output directories.
- Configured Python interpreter exists.
- Configured `launcher` exists.

If verification fails, mark the engine `UNAVAILABLE` or `REVISION_MISMATCH`. Do not automatically repair or upgrade it during a job.

## 10.3 SupoClip — optional remote Linux adapter

- Disabled by default.
- Requires explicitly configured Linux endpoint and authentication secret supplied through environment.
- No local Docker/WSL2 setup is assumed or required.
- Remote deployment owns PostgreSQL, Redis, ARQ, model runtime and SupoClip lifecycle.
- Local adapter does not start/stop shared remote services.
- Adapter uploads the canonical source.
- Verify remote source hash where supported.
- Submit a task.
- Poll with bounded backoff.
- Download outputs to a local temporary path.
- Validate locally.
- Record remote task IDs.

### Transport security

- Require HTTPS by default.
- Reject plain HTTP unless `allow_insecure_http: true` is explicitly configured.
- Plain HTTP override is intended only for controlled private LAN/Tailscale-style setups.
- Never place tokens in URLs or logs.
- Never log authorization headers.

Missing/unreachable endpoint reports `UNAVAILABLE` and does not block other engines.

Remote cancellation is best-effort unless the service confirms it. If task state remains unknown after the deadline, report `CANCEL_UNCONFIRMED` and retain the remote task reference.

Do not provision a Linux deployment automatically as part of the initial application milestone.

Phase 1C took approximately 296 seconds from task submission through clip retrieval. It recorded two 60-second edge-review timeouts and retained resolved edges as fallback. Preserve this limitation in execution notes.

Use the exact environment variable:

`SUPOCLIP_API_TOKEN`

The configured SupoClip endpoint must use HTTPS by default.

Reject plain HTTP when `allow_insecure_http` is false.

Only permit plain HTTP when the user explicitly enables `allow_insecure_http: true` for a trusted private network endpoint. Warn in the engine diagnostic and never send a bearer token to an unapproved host.

Do not place bearer tokens in URLs or logs.

## 10.4 Licensing

- Clips Kitty core is AGPL-3.0-or-later; the separate MIT SDK does not replace the core license.
- OpenShorts core and cloud directory have different licensing; do not pull separately licensed cloud components into the local CLI profile.
- SupoClip uses a noncommercial source license. Confirm terms before team, client, company or broader commercial use.
- Retain engine license/revision references in the engine manifest.
- This document is not legal advice.

---

# 11. Process supervision, ports and resource policy

Every application-owned child process must be tracked by execution ID.

Record:

- Executable.
- Redacted arguments.
- Working directory.
- PID and creation time.
- Start/end timestamps.
- Exit code.
- Ownership mode.
- Cleanup outcome.

## 11.1 Windows process lifecycle

Use a real process-tree containment mechanism.

The reviewed OpenShorts launcher uses a Win32 Job Object with kill-on-close.

For other child processes, implement a Windows Job Object supervisor or reviewed equivalent. Killing only the parent PID is insufficient.

On Linux runner hosts, use process groups/sessions.

Do not create a fake `fcntl` shim.

## 11.2 Resource policy

Initial defaults:

- One active job.
- One active engine.
- CPU-first.
- One render worker where configurable.
- No assumed GPU acceleration.
- No persistent private model servers by default.
- Stop private engine/model processes after use when supported.

Before launching a heavyweight engine, perform storage and available-memory preflight.

Resource telemetry is useful but must not block core functionality.

## 11.3 Port policy

- Main API: `127.0.0.1:8080`.
- Clips Kitty observed API: `127.0.0.1:8765`.
- OpenShorts private model server: loopback, dynamically allocated or explicitly checked free port passed to its launcher.
- SupoClip: configured remote endpoint only.

Port conflict is a typed failure.

Never solve it by binding to all network interfaces.

Record actual endpoint and whether the service is owned or external.

---

# 12. Job orchestration and processing modes

## 12.1 Durable job queue

API validates the request and inserts the job plus its execution plan in one transaction.

It returns `202 Accepted` with a job ID after the database commit.

The API never invokes an engine in the request handler.

The `processing_jobs` table is the durable queue.

Runner flow:

1. Start the independent lease heartbeat.
2. Acquire or renew the single-Runner lease.
3. In a short `BEGIN IMMEDIATE` transaction, select the oldest eligible queued job.
4. Atomically claim it and set `PREPARING`/Runner ownership.
5. Persist the current lease epoch.
6. Commit before external work.
7. Execute the plan sequentially.
8. Persist each state transition and artifact as it occurs.
9. Reconcile terminal job state.
10. Poll again after a short configurable delay.

A second Runner must not claim work while the lease is valid.

If a Runner crashes, a replacement waits for lease expiry and reconciles nonterminal work before claiming new jobs.

Never hold DB transactions during external work.

## 12.2 Runner lease and fencing

The lease record contains:

- `owner_id`
- `lease_epoch`
- `heartbeat_at`
- `lease_expires_at`
- `process_started_at`

Every successful new lease acquisition increments the monotonic `lease_epoch`.

The current Runner must include its `owner_id` and `lease_epoch` in every execution/job state write.

Updates must be conditional on the currently persisted owner and epoch.

If the conditional update affects zero rows, the Runner has lost ownership and must stop making state changes.

### Independent heartbeat

The lease heartbeat must run in a dedicated background thread, not in the execution event loop.

Reasons:

- Hashing large media can block an event loop if performed synchronously.
- FFprobe/FFmpeg and blocking adapters can take substantial time.
- A long engine operation must not starve the heartbeat.

The heartbeat thread:

- Uses its own SQLite connection.
- Uses short transactions.
- Updates only the current matching owner/epoch.
- Does not share SQLAlchemy sessions with the Runner execution thread.
- Stops when ownership is lost or shutdown completes.

The Runner must not interpret an expired lease as proof that an old engine process has stopped.

Before a replacement Runner starts new heavyweight work, it must reconcile the previous process ownership and confirm that stale local process trees are no longer active where possible.

### Laptop sleep/wake behaviour

Use monotonic time for in-process elapsed execution deadlines.

Use UTC timestamps for durable audit and lease records.

On Windows resume from sleep/hibernate:

- Detect a significant execution/heartbeat gap.
- Treat an in-flight execution as potentially interrupted.
- Reconcile process state and outputs.
- Do not automatically mark a job `TIMED_OUT` merely because UTC wall time advanced while the laptop slept.
- Do not allow a stale Runner to write after a newer lease epoch has been acquired.

If execution continuity cannot be confirmed, mark the execution/job `INTERRUPTED` and require reconciliation or a new attempt.

A job interrupted by machine sleep is not silently restarted.

Add a monotonically increasing `lease_epoch`:

| Field | Purpose |
|---|---|
| `id` | Single fixed row |
| `owner_id` | Unique runner instance UUID |
| `lease_epoch` | Monotonically increasing fencing token |
| `heartbeat_at` | Last successful heartbeat |
| `lease_expires_at` | Lease expiry |
| `process_id` | Runner PID |
| `host_id` | Local host identity |

Whenever a new runner acquires an expired lease, it must atomically increment `lease_epoch`.

The runner stores its acquired `(owner_id, lease_epoch)` pair in its immutable runtime context.

Every runner-owned state write must verify that both values still match the current lease row.

If either differs, the runner is stale and must:

1. Stop claiming work.
2. Stop issuing new engine operations.
3. Signal cancellation to its active execution.
4. Avoid writing further job or execution state.
5. Release resources it can prove it owns.
6. Exit with a stale-lease diagnostic.

A stale runner must never overwrite state written by a newer runner.

### Dedicated lease renewal

Lease renewal must not depend on the main orchestration loop or engine execution coroutine.

Use a dedicated heartbeat thread or independently scheduled task with its own SQLite connection.

Initial policy:

- Heartbeat interval: 5 seconds.
- Lease expiry: 30 seconds.
- Heartbeat operation: short atomic conditional update.
- Heartbeat timeout: bounded.
- Heartbeat failure: signal the main runner to stop accepting work and enter safe shutdown.

The heartbeat must not share a SQLAlchemy session or connection with the orchestration thread.

A successful heartbeat must verify the current `(owner_id, lease_epoch)` pair.

Sleep/wake, CPU saturation or a long FFmpeg validation operation must not permit a stale runner to continue writing after its lease has been replaced.

### Runner-side cancellation watcher

The API cancellation endpoint only persists `cancel_requested_at`. It does not directly manipulate engine processes.

While a job is active, the runner must start a cancellation watcher that:

1. Uses an independent database session/connection.
2. Polls the active job's `cancel_requested_at` every 1–2 seconds.
3. Observes runner shutdown and lease-loss signals.
4. Trips the execution context's cancellation token when cancellation is requested.
5. Stops polling after execution reaches a terminal state.

The watcher must run independently of blocking engine calls and FFmpeg validation.

The adapter must receive the cancellation token and observe it at appropriate boundaries.

If an adapter is blocked in a non-interruptible external call, the runner must invoke its explicit cancellation method using the prepared execution handle.

The runner must not mark a job `CANCELLED` until owned processes are reconciled and the outcome is known. Otherwise use `CANCEL_UNCONFIRMED` for the execution and `INTERRUPTED` or another justified job state.

All runner-owned writes that advance jobs, executions, clips or cleanup state must be executed through a helper that verifies the current fencing pair inside the same short write transaction.

If fencing verification fails, roll back the state write.

The API may persist a cancellation request without owning the runner lease. It must not directly change execution state or claim that cancellation completed.

## 12.3 Job states


~~~text
QUEUED
  -> PREPARING
  -> RUNNING
  -> SUCCEEDED
  -> PARTIAL_SUCCESS
  -> FAILED
  -> CANCELLING
  -> CANCELLED
  -> CANCEL_UNCONFIRMED
  -> INTERRUPTED
~~~

Terminal meanings:

- `SUCCEEDED`: required execution plan completed successfully.
- `PARTIAL_SUCCESS`: at least one valid result exists but one or more required executions failed, were unavailable or were interrupted.
- `FAILED`: no valid clips were produced.
- `CANCELLED`: user cancellation was confirmed and owned work reconciled.
- `CANCEL_UNCONFIRMED`: cancellation was requested but remote or process outcome remains unknown.
- `INTERRUPTED`: process/machine stopped and outcome is not yet safely confirmed.

## 12.4 Execution states


~~~text
PENDING
  -> PREPARING
  -> RUNNING
  -> COLLECTING
  -> VALIDATING
  -> SUCCEEDED
  -> PARTIAL_SUCCESS
  -> FAILED
  -> TIMED_OUT
  -> CANCELLING
  -> CANCELLED
  -> CANCEL_UNCONFIRMED
  -> UNAVAILABLE
  -> SKIPPED
  -> INTERRUPTED
~~~

Failure classes:

- `CONFIGURATION_ERROR`
- `UNAVAILABLE`
- `PORT_CONFLICT`
- `STARTUP_FAILURE`
- `INPUT_REJECTED`
- `ENGINE_CRASH`
- `TIMEOUT`
- `ZERO_OUTPUT`
- `INVALID_OUTPUT`
- `ALREADY_PROCESSED`
- `INSUFFICIENT_DISK_SPACE`
- `MEDIA_VALIDATION_TIMEOUT`
- `RESOURCE_PREFLIGHT_FAILED`
- `RESOURCE_EXHAUSTED`
- `CANCELLED`
- `CANCEL_UNCONFIRMED`
- `UNKNOWN`

Editorial weakness is never a failure class.

Add to `processing_jobs`:

- `primary_status` — nullable state of the primary execution.
- `primary_finished_at` — nullable timestamp.

Add to `engine_executions`:

- `role` — `primary`, `shadow`, `fallback` or `compare`.

For `Single` and `Compare`, use the applicable execution role (`primary` for Single; `compare` for Compare).

For Fallback, the first configured engine has role `primary`; subsequent attempts have role `fallback`.

For Shadow, the first execution has role `primary`; remaining executions have role `shadow`.

When the primary execution has been validated:

1. Persist `primary_status` and `primary_finished_at`.
2. Make primary clips available to the API and browser UI.
3. Continue shadow executions sequentially.
4. Do not mark the overall job terminal until the configured shadow work is completed or skipped.

The UI must distinguish primary and shadow results without implying that shadow results replace primary results.

## 12.5 Mode semantics

### Single

Run exactly one selected engine.

Job state follows that execution.

### Compare

Create one execution per selected engine in requested order.

Run sequentially and continue after failure/unavailability.

Preserve each result independently.

Final state:

- `SUCCEEDED` if all requested executions succeeded.
- `PARTIAL_SUCCESS` if at least one succeeded and at least one failed, was unavailable or was skipped.
- `FAILED` if no valid clips were produced.

### Fallback

Run engines in explicit priority order.

Advance only after technical failure:

- Crash.
- Timeout.
- Unavailable.
- Zero valid clips.
- Invalid output.

Stop after the first technically successful execution with one or more valid clips.

Preserve valid partial outputs from failed attempts.

For Fallback mode:

- If an earlier engine fails or produces zero technically valid clips, but a later fallback engine produces at least one technically valid clip, the overall job is `SUCCEEDED`.
- The earlier failed executions remain recorded as failed.
- The successful fallback execution is recorded with role `fallback`.
- If the winning fallback execution itself produces valid clips alongside an execution failure, the job is `PARTIAL_SUCCESS`.
- If no configured engine produces a technically valid clip, the job is `FAILED`.
- A cancelled fallback job is `CANCELLED` only after cancellation is confirmed; otherwise it is `INTERRUPTED` or `PARTIAL_SUCCESS` depending on retained valid outputs and confirmed state.

A recovered fallback is a successful job. Do not mark it `PARTIAL_SUCCESS` solely because an earlier fallback attempt failed.

Never fallback because a human score is low.

### Shadow

Run primary first.

Make primary clips available as soon as validated and persisted.

Persist `primary_status` and `primary_finished_at` independently of overall job status.

Then run shadow engines sequentially.

Shadow failure does not invalidate primary success.

The UI must distinguish:

- Primary result available.
- Shadow comparison still running.
- Shadow comparison completed.
- Shadow comparison partially failed.

---

# 13. Cancellation, shutdown and restart recovery

## 13.1 Cancellation

API writes `cancel_requested_at` and returns the current job status.

The Runner owns cancellation.

A cancellation watcher polls SQLite every 1–2 seconds while an execution is active.

When cancellation is detected:

1. Stop scheduling further engines.
2. Set the in-memory cancellation token.
3. Invoke `adapter.cancel(context, prepared)`.
4. Request engine-native cancellation where supported.
5. Wait a bounded grace period.
6. Terminate owned process trees if still active.
7. Verify cleanup where possible.
8. Reconcile already-written outputs.
9. Mark `CANCELLED` only when outcome is known.
10. Otherwise mark `CANCEL_UNCONFIRMED` or `INTERRUPTED`.

Never delete partial outputs or logs.

Do not mark cancellation complete merely because the API accepted the request.

## 13.2 Shutdown

- Stop accepting new jobs.
- Persist shutdown intent.
- If an execution is active, request cooperative cancellation.
- Wait the configured grace period.
- Terminate owned children if required.
- Persist known state.
- Stop heartbeat thread.
- Release the Runner lease only if still the current owner.
- Never terminate externally managed services.

## 13.3 Restart reconciliation

At startup inspect nonterminal jobs/executions.

- If an owned process is confirmed gone, mark the attempt `INTERRUPTED` unless retained output can be safely validated and reconciled.
- Do not blindly resubmit remote tasks; query remote task state first.
- A retry creates a child processing job and new execution attempts and workspaces. See Section 19.
- Scan temporary/unreferenced artifacts.
- Reconcile only when identity is clear.
- Otherwise leave for inspection.
- Never overwrite an earlier attempt's artifacts.
- A stale Runner must not overwrite state owned by a newer lease epoch.

---

# 14. Output normalization and validation

Shared normalization and validation must be implemented before the first engine adapter is integrated.

This avoids engine-specific temporary validation code and establishes one common output pipeline.

## 14.1 Normalized artifact descriptor

Each engine parser returns:

- Native artifact reference.
- Optional title/description.
- Optional source timestamps.
- Optional transcript/caption and provenance.
- Native metadata reference.
- Local path or remote download reference.

Missing fields remain null.

## 14.2 Validation pipeline

For each candidate:

1. Verify file exists and is nonzero.
2. Run FFprobe.
3. Require readable video stream and positive duration.
4. Record dimensions, frame rate, codecs, duration and audio presence.
5. Run full FFmpeg decode with error-on-invalid-data.
6. Record aspect ratio and portrait/landscape orientation.
7. Record missing-audio warning where applicable.
8. Calculate SHA-256.
9. Atomically publish.
10. Persist normalized clip metadata.

A decodable landscape clip may remain technically valid with an orientation warning.

Validation is not editorial scoring.

Preserve valid siblings if another output is invalid.

Keep invalid artifact metadata and diagnostics under the execution.

Preserve raw engine response even if parsing fails.

Zero valid clips is a technical failure for fallback.

## 14.3 FFmpeg resource limits

Full decode validation must not starve the API/UI.

Use:

- Configurable validation timeout.
- Initial default timeout of 120 seconds.
- Initial `-threads 2` cap.
- Cancellation support.
- Captured FFmpeg diagnostics.

A decode timeout is a validation failure, not proof that the engine itself crashed.

Full decode validation must be resource-bounded.

Use a configurable default of two FFmpeg threads:

```text
-threads 2
```

Apply a configurable per-clip validation timeout, initially 120 seconds.

If validation times out:

- Terminate only the validation process owned by the current execution.
- Record `MEDIA_DECODE_FAILED` or a dedicated `MEDIA_VALIDATION_TIMEOUT` failure.
- Retain the artifact and logs.
- Do not publish it as a valid clip.
- Continue validating other candidates where safe.

The validation subprocess must not block the FastAPI request loop.

Use the runner or a bounded executor for validation. Do not start unbounded parallel FFmpeg validation tasks.

## 14.4 Audio sanity warning

FFprobe audio-stream presence alone does not prove that the audio contains audible content.

Add a lightweight optional silence/loudness check.

For example, use FFmpeg `volumedetect` and flag mean volume below the configured warning threshold (initial example: `-80 dB`).

This is a warning only.

Do not automatically invalidate an otherwise technically valid clip because of this check.

## 14.5 Technical vs editorial validity

Technical validation covers:

- File integrity.
- Decodability.
- Video stream.
- Duration.
- Metadata.
- Storage integrity.

Editorial evaluation covers:

- Story.
- Hook.
- Framing.
- Captions.
- Ending.
- Editing effort.

Do not merge the two.

---

# 15. Comparison and evaluation

Group clips by source and job.

If source start/end timestamps exist, calculate interval overlap and show timestamps.

Clips without source timestamps remain reviewable but receive no fabricated overlap group.

Use a simple configurable overlap threshold. Tune only after actual comparisons.

## 15.1 Editorial rubric

Use the six criteria defined in Section 5.6 for optional manual review. Automatic clip ranking is deferred to a later release. The initial release excludes automatic engine ranking and score-based routing.

Weighted score is computed only when all six fields exist.

Store individual scores and rubric version.

User decision is independent of weighted score.

## 15.2 Engineering metrics

Keep separate from editorial score:

- Elapsed time.
- Success/failure class.
- Attempt count.
- Manual intervention.
- Resource summary where available.
- Transcript mode/provenance.
- Engine/model revision.

## 15.3 Category comparisons

Every source carries a category.

Results and comparisons must expose the source category.

This enables later analysis of which engines perform better across:

- Podcasts.
- Gaming.
- Sports.
- Educational.
- Talking-head.
- Other.

Do not automatically rank engines or change routing in v1.

A small number of results is not sufficient evidence of general engine superiority.

## 15.4 Blind review

Blind review uses opaque labels and server-side mapping.

The API must not expose:

- Engine name.
- Execution ID.
- Normal clip ID.
- Engine-identifying paths.
- Engine-identifying filenames.
- Engine-specific response metadata.

Blind-review media must be served through a session-scoped opaque route:

`GET /media/blind-reviews/{session_id}/items/{opaque_label}`

The endpoint must:

1. Resolve the opaque label only within the specified active blind-review session.
2. Verify that the session is in a state permitting playback.
3. Resolve the underlying clip through the server-side `blind_review_items` mapping.
4. Never accept or expose a real `clip_id`, `execution_id`, engine key or original filename in the client-facing route.
5. Never redirect the browser to `/media/clips/{clip_id}`.
6. Resolve the registered media path beneath the configured data root.
7. Return media bytes directly through the opaque route.
8. Support HTTP byte ranges exactly as specified in Section 16.6.
9. Return `404` for unknown sessions, labels or inaccessible media without disclosing which part failed.
10. Avoid exposing engine identity through response headers, filenames, URLs or error messages.

The normal clip media route remains available outside blind-review sessions. The blind-review UI must exclusively use the opaque session-scoped endpoint.

Blind and normal evaluations are separate records. Do not overwrite one with the other.

---

# 16. API surface

Use versioned routes under `/api/v1`.

Return Pydantic response models, not ORM objects.

Errors contain stable code, message and optional details.

## 16.1 Initial routes

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | API and DB health |
| GET | `/engines` | Engine availability and capabilities |
| POST | `/sources/upload` | Stream upload and register |
| POST | `/sources/register` | Controlled local-file registration |
| GET | `/sources` | List sources |
| GET | `/sources/{id}` | Source detail |
| POST | `/sources/youtube` | Queue a YouTube ingestion and return 202 |
| GET | `/source-ingestions` | List ingestion status |
| GET | `/source-ingestions/{id}` | Read an ingestion status |
| POST | `/source-ingestions/{id}/cancel` | Request ingestion cancellation |
| POST | `/jobs` | Create job; return 202 |
| GET | `/jobs` | List jobs |
| GET | `/jobs/{id}` | Job and execution status |
| POST | `/jobs/{id}/cancel` | Request cancellation |
| GET | `/jobs/{id}/clips` | List clips |
| GET | `/clips/{id}` | Clip metadata |
| GET | `/clips/{id}/media` | Serve media with HTTP byte ranges |
| PUT | `/clips/{id}/evaluation` | Create/update normal evaluation |
| POST | `/review-sessions` | Start blind review |
| GET | `/review-sessions/{id}` | Get blind review items |
| POST | `/review-sessions/{id}/reveal` | End/reveal review |
| PUT | `/review-sessions/{id}/items/{label}/evaluation` | Save blind evaluation |

The Phase B2 ingestion routes use the same single Runner as engine jobs.

## 16.2 Upload contract

Initial upload:

`POST /api/v1/sources/upload`

- Request body: raw video bytes.
- Content type: `application/octet-stream`.
- Filename and category supplied through validated metadata.
- Server streams directly to `data/tmp`.
- Enforce maximum upload bytes while streaming.
- No whole-file buffering.
- No default C: multipart spooling.

Phase A source routes:

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/sources` | List registered sources |
| POST | `/api/v1/sources/upload` | Stream a local upload into managed temporary storage |
| POST | `/api/v1/sources/register` | Register a file beneath an allowed import root |
| GET | `/api/v1/sources/{source_id}` | Retrieve source metadata |
| GET | `/api/v1/sources/{source_id}/jobs` | List jobs for a source |

The source jobs route uses Phase B persistence and returns an empty collection for an existing source during Phase A.

## 16.3 Job creation request

Conceptual request:


~~~json
{
  "source_id": "uuid",
  "mode": "compare",
  "engines": [
    "clips_kitty",
    "openshorts"
  ],
  "primary_engine": null,
  "fallback_order": []
}
~~~

Validation:

- `single` requires exactly one engine.
- `compare` requires one or more unique engines.
- `fallback` requires a non-empty ordered list.
- `shadow` requires a primary engine.
- Reject unknown or duplicate engine keys.
- Reject invalid mode combinations.
- Snapshot source category and request parameters.
- Return `202` only after DB commit.

## 16.4 Duplicate-job protection

`POST /jobs` must support an `Idempotency-Key` header.

Persist the key and a canonical request fingerprint.

`POST /api/v1/jobs` accepts an optional `Idempotency-Key` header.

When the same key is received again with the same request fingerprint, return the original job ID and current status.

When the same key is reused with a different request fingerprint, return `409 Conflict`.

Additionally, prevent accidental active duplicates for the same normalized tuple:

`(source_id, mode, requested_engines_json, primary_engine, fallback_order_json)`

If an equivalent active job already exists, return `409 Conflict` with its existing job ID.

Terminal jobs do not block a new explicit job request.

## 16.5 Local-file registration

Local-file registration must not accept arbitrary remote clients or arbitrary filesystem paths.

Bind to loopback and validate paths against configured import roots.

Upload-only is acceptable for the first UI increment if secure local-file registration is not yet implemented.

## 16.6 Media serving

Serve only registered clip paths after resolving and verifying they remain under the configured clips directory.

Support HTTP Range requests for browser seeking.

Never accept a caller-supplied media path.

Blind review must use the opaque route described in Section 15.4.

---

| Method | Route | Purpose |
|---|---|---|
| GET | `/media/blind-reviews/{session_id}/items/{opaque_label}` | Serve blind-review media without exposing clip or engine identity |

The blind media endpoint must support:

- `Range` requests.
- `206 Partial Content`.
- `Content-Range`.
- `Accept-Ranges: bytes`.
- Correct `Content-Length`.
- Full-file responses when no Range header is present.
- Path confinement beneath the configured data root.

For blind-review responses:

- Do not send `Content-Disposition` containing an original filename.
- Do not send engine names, execution IDs, source IDs or internal paths.
- Do not expose upstream filenames or engine metadata.
- Use a neutral media content type based on validated media metadata.
- Do not redirect to the ordinary clip endpoint.

The server must authorize every request against the session-to-opaque-label mapping. Hiding the original clip ID in the UI alone is insufficient.

# 17. Minimal UI

Initial screens:

1. **Sources** — upload/register; show duration, category, hash and metadata.
2. **New job** — select source, mode, engines, primary/fallback order.
3. **Jobs** — show lifecycle state and per-engine progress.
4. **Results** — play clips, compare outputs, show technical metadata and transcript provenance.
5. **Evaluation** — rubric, notes, selected/rejected/maybe.
6. **Blind review** — add after normal evaluation works.

Use straightforward HTML templates and small JavaScript fetch calls.

Poll job status every few seconds initially.

WebSockets/SSE are unnecessary for v1.

No dashboard or analytics charts in the first increment.

The UI must disable or visibly acknowledge a job submission while the request is being processed, but backend idempotency remains authoritative.

---

# 18. Logging and diagnostics

Structured logs include:

- Timestamp.
- Level.
- Job ID.
- Execution ID.
- Engine key.
- Event.

Each execution retains engine stdout/stderr logs.

Record:

- Job claim.
- Lease acquisition/renewal/loss.
- Engine prepare/start.
- Remote task ID.
- Progress.
- Output discovery.
- Validation.
- Cancellation.
- Cleanup.
- Terminal state.

Never log:

- Tokens.
- Cookies.
- Authorization headers.
- Signed URLs.
- Full environment dumps.
- Source content.

Expose concise application/DB health and engine availability.

Do not expose arbitrary environment values or sensitive local paths through API responses.

---

# 19. Retry and error policy

- Configuration/unavailable errors are not automatically retried.
- Startup failure may receive one bounded retry only if plausibly transient and no output exists.
- Engine execution retries default to zero.
- Timeout is technical failure; preserve already-collected valid clips.
- Invalid outputs are recorded; valid siblings remain.
- Remote polling/network failures may retry with bounded backoff inside the job deadline.
- Never blindly resubmit an ambiguous remote task without idempotency or task lookup.
- Each retry gets a new execution attempt, workspace and immutable snapshot.
- Never overwrite prior artifacts.
- A failed fallback attempt may be recovered by a later successful fallback attempt.
- A failed attempt with retained valid partial outputs remains visible. Apply the recovered-fallback status rules in Section 12.5.

---

A retry always creates a new `processing_jobs` row.

It never reopens or mutates a terminal job.

The new job:

- References the original through `parent_job_id`.
- Uses a fresh job ID and execution workspaces.
- Preserves the original source ID.
- Records the retry request and selected engines.
- Leaves all prior job, execution and clip evidence unchanged.

Default retry selection:

- Retry only failed, interrupted, timed-out or unavailable engine executions from the parent job.
- Do not rerun engines that already completed successfully.
- Allow an explicit `all=true` option to rerun every originally selected engine.
- Never reuse an old execution's workspace or raw output directory.

The retry is a new processing request, not a state transition on the old job.

# 20. Security and local-only assumptions

Bind the API and local engine services to loopback by default.

Do not expose to LAN without explicit configuration and separate review.

Keep tokens in environment/OS secret storage.

Validate uploads and paths.

Confine filesystem access to configured roots.

Use subprocess argument arrays with `shell=False`.

Enforce request limits and timeouts.

Serve only registered files.

Treat engine outputs, transcripts and generated text as untrusted; escape them in the UI.

Never execute commands or paths returned by an engine.

No user-account system or enterprise authentication stack is required initially.

SupoClip remote transport must use HTTPS unless an explicit private-network override is configured.

---

# 21. Implementation sequence

Implement in small verified increments, not as one large build.

The shared clip pipeline must exist before engine adapters are integrated.

## Phase A — Application foundation

- Configuration and logging.
- SQLite schema and migrations.
- FastAPI startup and health.
- Minimal browser UI shell.
- Source registration and local upload.
- Media probing and source storage.
- Filesystem safety and disk-space preflight.

**Gate:** Local source registration and persistence are reliable. No engine integration or YouTube URL ingestion is required.

## Phase B — Durable jobs, runner and common clip pipeline

- Job and execution state machines.
- Single-runner lease and fencing.
- Durable queue claiming.
- Cancellation propagation.
- Startup reconciliation.
- Operational scripts.
- Clip normalization.
- FFprobe and FFmpeg validation.
- Clip database persistence.
- Atomic artifact publication.
- Bounded process supervision.
- Windows filesystem retry behavior.

**Gate:** The runner can execute a controlled fixture workflow, register and validate a clip, reconcile interruption and preserve evidence.

## Phase B2 — Asynchronous YouTube ingestion

- `source_ingestions` table.
- Durable ingestion task processing.
- `yt-dlp` execution and cancellation.
- Source hashing, probing and publication.
- Ingestion status API.

**Gate:** A URL ingestion request returns promptly and completes or fails through the runner.

## Phase C — Clips Kitty

- Exact revision verification.
- Service health and lifecycle.
- Job submission and polling.
- Clip inventory and export.
- Common normalization and validation pipeline.
- Provenance persistence.

**Gate:** A real local source produces a validated, persisted clip through the existing Phase B pipeline.

## Phase D — OpenShorts

- Verify pinned base revision and reviewed patch.
- Execute the qualified Windows CLI profile.
- Collect raw output and sidecar.
- Use the common normalization and validation pipeline.
- Preserve provenance and cleanup evidence.

**Gate:** A real local source produces a validated, persisted clip through the same common pipeline.

## Phase E — Comparison and evaluation

- Compare mode.
- Fallback mode.
- Shadow mode.
- Candidate grouping.
- Blind-review sessions.
- Optional six-criterion manual evaluation.
- HTTP byte-range playback.
- Comparison UI.

**Initial-release gate:** End-to-end comparison, playback, valid output retention and optional manual and blind review work. Automatic evaluator inference, scoring and ranking are deferred. The [evaluator design](PHASE_E_EVALUATOR_DECISION.md), [provider qualification](PHASE_E_WINDOWS_PROVIDER_EVIDENCE.md) and [calibration protocol](PHASE_E_CALIBRATION_PREPARATION.md) remain available for the future evaluator release.

## Phase F — Optional SupoClip

Only after the native application is stable:

- Configure external Linux endpoint.
- Authentication.
- Upload and task submission.
- Polling and retrieval.
- Remote cancellation uncertainty.
- Local media validation.

**Gate:** A configured endpoint passes an independent integration test.

## Implementation discipline

Use focused tests and runtime checks proportional to each change.

Do not run a full three-engine end-to-end suite after every small edit.

At milestone completion report:

- Commit SHA.
- Changed files.
- Validation performed.
- Results.
- Known limitations.

Submit each major milestone for independent review before starting its dependent milestone.

---

# 22. Initial release acceptance criteria

1. API and Runner start/stop locally without Docker or WSL2.
2. Sources can be uploaded and registered safely.
3. Large uploads stream to D: without default C: multipart spooling.
4. Upload size limits are enforced during streaming.
5. Local-file registration is confined to configured import roots.
6. Source content is SHA-256 hashed and duplicate content is detected.
7. Source metadata and category persist across restart.
8. Jobs persist and recover sensibly after restart.
9. Duplicate active job submissions are prevented.
10. Only one Runner and one active engine execute at a time.
11. Runner heartbeat remains independent of blocking engine execution.
12. Lease fencing prevents stale Runner state writes.
13. API remains responsive during engine work.
14. Cancellation reaches active adapters and does not falsely report success.
15. Clips Kitty and OpenShorts use their pinned Phase 1-qualified profiles or report clear `UNAVAILABLE` status.
16. SupoClip is optional and cannot block local engines when unconfigured.
17. SupoClip transport uses HTTPS by default.
18. Each execution retains immutable config/version/transcript provenance and logs.
19. Shared clip normalization and validation are used by every engine.
20. Compare continues after one engine fails and preserves other results.
21. Fallback advances only on technical failure.
22. Shadow exposes primary results before shadow completion.
23. Playable clips pass FFprobe and full decode validation.
24. FFmpeg validation has timeout and thread limits.
25. Valid clips are retained regardless of editorial quality.
26. User can browse and play clips. Saving manual evaluations is supported and optional.
27. The server computes the weighted score for every complete manual evaluation.
28. Whenever normal or blind evaluations are submitted, they remain separate.
29. Blind media access does not leak engine identity.
30. Media serving is path-confined and supports byte ranges.
31. Windows atomic publication has bounded retry behaviour.
32. Storage and memory preflight run before heavyweight engine execution.
33. Cancellation/shutdown reconcile owned child processes.
34. Native local path requires no paid API, cloud subscription, PostgreSQL, Redis or distributed infrastructure.
35. Automatic evaluator execution, automatic editorial scores and automatic clip ranking remain disabled in the initial release.

---

# 23. Open items and implementation gates

These are explicit verification items, not hidden assumptions.

| Item | Required resolution | Gate |
| --- | --- | --- |
| Clips Kitty contract | Resolved in Phase C (`26183b9461cef06ed7090d3249e19531d9831e99`, `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`) | Phase C (Accepted) |
| OpenShorts patch provenance | Resolved in Phase D (`68b849467e093485d293cdbe86683aec53aa8be3`, `da6f279a73c66ee33fb7a947f5f974bd5140d75c`) | Phase D (Accepted) |
| Shared transcript support | Record per-engine transcript provenance in initial release; cross-engine parity check preserved | Phase E / release |
| SupoClip remote contract | Phase F `INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE` (criterion 17 deferred with Phase F; criterion 16 verified absent) | Deferred beyond initial release |
| SQLite transaction implementation | Resolved in Phase A/B (`BEGIN IMMEDIATE`, `busy_timeout`, `WAL`) | Phase A/B (Accepted) |
| Windows upload spooling | Resolved in Phase A (direct D: `data/tmp` streaming) | Phase A (Accepted) |
| Windows process ownership | Resolved in Phase B/C/D (`WindowsJob` kill-on-close + `processes.jsonl`) | Phase B-D (Accepted) |
| Blind review media | Resolved in Phase E (`/media/blind-reviews/{session_id}/items/{opaque_label}`) | Phase E (Accepted) |
| Resource thresholds | Enforced via `app/resources.py` preflight (`minimum_system_free_bytes`, `minimum_available_memory_bytes`, data reserve) | Release integration |
| YouTube URL ingestion | Resolved in Phase B2 (`7cf56404b60a96fbde2159ac19e198a831c0f4a0`) | Phase B2 (Accepted) |
| Migration mechanism | Resolved in Phase A-E (numbered SQL migrations `001`-`005` + `PRAGMA user_version`) | Phase A-E (Accepted) |

The first four engine-specific gates must be resolved before the corresponding adapter is considered complete.

These gates do not justify inventing behaviour or adding infrastructure prematurely.

---

# 24. Version 0.2.0 change summary

Compared with v0.1.0:

### P0 closures

1. Removed the misleading synchronous/queued YouTube ingestion contract from the initial scope. Added a future durable ingestion model.
2. Replaced default multipart upload spooling with direct streamed upload to the configured D: temporary directory and an enforced size limit.
3. Added independent Runner heartbeat, lease epoch fencing, stale-owner write protection and sleep/wake reconciliation.
4. Added a SQLite cancellation watcher and adapter cancellation contract carrying `ExecutionContext` and `PreparedEngine`.
5. Specified an explicit SQLAlchemy/pysqlite transaction strategy for critical `BEGIN IMMEDIATE` writes.

### P1 closures

1. Moved normalization, FFprobe/FFmpeg validation and clip persistence into Milestone 3, before engine integration.
2. Split Clips Kitty into contract verification (4a) and adapter implementation (4b).
3. Added source category, execution role and primary readiness state.
4. Added opaque blind-review media access.
5. Added multiple evaluation contexts to preserve normal and blind evaluations.
6. Added storage/memory preflight and Windows atomic rename retries.
7. Added missing configuration fields and corrected `SUPOCLIP_API_TOKEN`.
8. Added HTTPS-by-default SupoClip transport.
9. Added job idempotency and duplicate-active-job protection.

### P2 closures

1. Defined fallback terminal status for recovered and partial-output cases.
2. Added optional silent-audio warning.
3. Added FFmpeg decode timeout and thread cap.
4. Made weighted score server-computed and recalculated on every evaluation update.

---

**End of LLD v0.2.1 — APPROVED FOR PHASE A**

**Implementation authorization:** Phase A only. Its independent review is required before Phase B.
