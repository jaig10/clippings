# Low-Level Design (LLD)
## YouTube Shorts Clipping & Evaluation Platform

**Version:** 0.1.0  
**Status:** DRAFT — ready for independent review  
**Parent architecture:** HLD v1.0.0 (ACCEPTED)  
**Baseline HEAD:** 931ea5118a236bf7c10bb929fe7596932d1167e7  
**Target:** Native Windows 11 application; optional separately hosted Linux runtime for SupoClip

---

## 1. Purpose and constraints

This document translates the accepted HLD into an implementation-oriented design, using the accepted Phase 1 engine evidence and the 2 December 2026 workstation inventory.

The application is a personal local-first tool. Keep it small: one Python/FastAPI modular monolith, one local background runner, SQLite, local files, and replaceable engine adapters. Do not introduce PostgreSQL, Redis, Celery, Kubernetes, a cloud control plane, or a separate frontend application.

### 1.1 Invariants

1. Acquire/register a source once and reuse the same bytes for all engines in a comparison.
2. Track each engine execution independently.
3. Compare mode continues after an individual engine failure.
4. Fallback is triggered only by technical failure, never editorial quality.
5. Preserve every technically valid clip, including weak clips.
6. Preserve raw engine output, execution snapshots, and useful logs.
7. Historical execution configuration and version snapshots are immutable.
8. One active job and one active engine execution at a time initially.
9. An unavailable optional engine must not block other engines.
10. SupoClip is an optional Linux-backed adapter, not a local Windows dependency.
11. The application orchestrates existing engines; it does not rebuild their clipping logic.
12. No automatic publishing or automatic engine ranking/routing in the initial release.

### 1.2 Out of scope

YouTube publishing/Analytics, automatic engine ranking, multi-user support, public remote access, distributed workers, cloud deployment, advanced media-quality scoring, automatic deletion of weak clips, native Windows SupoClip porting, and unqualified full API/cloud deployments of the engines.

---

## 2. Phase 1 evidence and implementation decisions

| Engine | Accepted evidence | Initial integration | Limitations |
|---|---|---|---|
| Clips Kitty | Native Windows CPU API/local-model smoke produced a valid vertical clip; loopback API observed at port 8765 | Local API adapter, with explicit service/model lifecycle ownership | Synthetic source only; limited editorial evidence; exact API and launch contract must be confirmed from pinned checkout |
| OpenShorts | Native Windows CPU CLI port passed external-transcript and local-ASR runs; cancellation trials cleaned up the process tree | One-shot local CLI adapter using the reviewed patch on pinned upstream base | Only bounded local-MP4 CPU profile qualified; full API/cloud workflows not qualified |
| SupoClip | One CPU-only Linux Compose task produced a valid clip | Optional remote Linux adapter; unavailable if endpoint is not configured | Native Windows, cancellation, multi-job, restart, and repeat performance not qualified |

Pinned revisions:

- Clips Kitty tested revision: 8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672.
- OpenShorts upstream base: 28be61e92f478393bf387108ba88b9c491bb66f2.
- OpenShorts reviewed port commit: 3200a8690526e22640950bb9ad450ee8e1263762.
- OpenShorts patch: patches/openshorts-windows-cli.patch.
- SupoClip upstream revision: 0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53.

Do not silently track upstream main. Engine upgrades are deliberate changes requiring a new smoke test. The OpenShorts managed checkout must verify the reviewed patch hash and apply it cleanly to the exact base before use.

### 2.1 Workstation implications

The inventory records Windows 11, Intel i5-10210U (4 cores / 8 logical processors), approximately 7.76 GiB RAM with approximately 1.25 GiB free at capture, C: with approximately 8.79 GiB free, and D: with approximately 202.73 GiB free.

Consequences:

- Default application data, engine checkouts, model/cache data, scratch, and outputs to a configurable D: root.
- Configure explicit FFmpeg, FFprobe, yt-dlp, Python interpreter, and model paths; none should be assumed to be on system PATH.
- Keep CPU-first, sequential execution.
- Do not leave model servers or heavyweight engine processes resident unless explicitly configured.
- Treat inventory values as a dated snapshot, not a guaranteed capacity baseline.
- Docker daemon was unreachable and WSL2 was not installed. Neither is required for the native Windows path.

---

## 3. Runtime topology and repository layout

### 3.1 Processes

Run two application-owned processes:

1. **API process:** FastAPI, browser UI, request validation, database reads/writes, and cancellation requests.
2. **Runner process:** one local Python process that claims and executes durable jobs from SQLite. It owns engine invocation and execution progression.

Engine processes/services are either started/stopped by their adapter or treated as externally managed. Model servers are separate lifecycle resources and must be tracked. SupoClip's PostgreSQL, Redis, ARQ worker, and model runtime belong to its separately managed Linux deployment.

Run API and runner separately. This keeps long-running media processing out of HTTP requests and avoids duplicate runners caused by development reloaders. A PowerShell startup script may launch both. Production-like local use must not use auto-reload.

The runner must acquire a single-instance lease. A second runner exits with a clear diagnostic instead of competing for work.

### 3.2 Logical repository structure

Create modules incrementally; do not create empty packages pre-emptively.

~~~text
app/
  api/routes/
  core/                 # config, errors, logging
  sources/               # ingestion, yt-dlp, probing
  jobs/                  # job service, runner, state transitions
  engines/               # base contract, registry, adapters, process supervisor
  clips/                 # normalization, validation, media access
  evaluation/
  storage/               # database, models, repositories
  ui/                    # templates and small static JS/CSS
  main.py
scripts/
  start.ps1
  stop.ps1
config/
  settings.example.yaml
data/                    # ignored by Git
docs/
  HLD.md
  LLD.md
  implementation-plan.md
tests/
~~~

Serve a minimal HTML/JavaScript UI from FastAPI. A separate frontend build system is not required initially.

---

## 4. Configuration

Use one YAML settings file with environment-variable overrides for secrets and machine-specific values. Validate it at startup. Never commit API tokens or private paths that are machine-specific.

Example configuration shape (illustrative; paths and engine commands must be verified during implementation):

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

media:
  ffmpeg_path: D:/tools/ffmpeg/bin/ffmpeg.exe
  ffprobe_path: D:/tools/ffmpeg/bin/ffprobe.exe
  yt_dlp_path: D:/tools/yt-dlp.exe
  allowed_extensions: [mp4, mov, mkv, webm]

engines:
  openshorts:
    enabled: true
    mode: local_cli
    checkout: D:/youtube-clippings/engines/openshorts
    python_path: D:/youtube-clippings/engines/openshorts/.venv/Scripts/python.exe
    launcher: windows_cli.py
    upstream_base: 28be61e92f478393bf387108ba88b9c491bb66f2
    reviewed_port_commit: 3200a8690526e22640950bb9ad450ee8e1263762
    timeout_seconds: 420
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
    base_url: ""
    connect_timeout_seconds: 5
    job_timeout_seconds: 1800
    api_token_env: SUPCLIP_API_TOKEN
~~~

Rules:

- The example does not assert that these paths or launch commands already exist.
- Each engine's launch command, health endpoint, request schema, task polling, cancellation, output retrieval, and shutdown behavior must be verified against the pinned checkout/deployment.
- Missing paths, wrong revisions, or failed health checks result in a clear UNAVAILABLE state; do not silently use another checkout.
- SupoClip remains disabled until a Linux endpoint is explicitly configured.
- Redact secrets from logs and execution snapshots.
- Prefer absolute executable and data paths.

---

## 5. Domain model

Use UUID string identifiers and UTC ISO-8601 timestamps. Store durations/source offsets as finite non-negative numeric seconds.

### 5.1 Source

Fields: id, original_name, source_type (upload/local_file/youtube_download), sanitized source reference, stored_path, sha256, size_bytes, duration_seconds, width, height, has_video, has_audio, created_at.

SHA-256 identifies the actual file bytes. If identical content already exists, return the existing source record and discard the duplicate temporary copy by default. Do not silently replace a source file. Changed bytes create a new source record.

### 5.2 Processing job

Fields: id, source_id, mode, status, ordered requested_engines JSON, primary_engine, fallback_order JSON, created_at, started_at, finished_at, cancel_requested_at, cancelled_at, sanitized error code/message, request_snapshot_json.

### 5.3 Engine execution

One row per engine attempt. Fields: id, job_id, engine_key, attempt_number, sequence_number, status, engine_version/revision, adapter_version, immutable config_snapshot_json, transcript_source, transcript_sha256, started_at, finished_at, duration_seconds, process_exit_code, failure_class, error_code/message, raw_output_path, log_path, resource_summary_json.

The snapshot records the resolved settings actually passed to the engine, engine revision, model/provider details where available, transcript provenance, and relevant non-secret runtime paths. Editing current configuration must not alter historical executions.

### 5.4 Clip

Fields: id, source_id, job_id, execution_id, engine_key, file_path, sha256, size_bytes, source_start_seconds, source_end_seconds, duration_seconds, width, height, fps, video_codec, audio_codec, has_audio, title, description, transcript_text, validation_status, validation_json, raw_output_reference, created_at.

Unknown metadata remains null; never infer source timestamps from output duration or filenames. Invalid artifacts remain in execution evidence but are not exposed as playable valid clips.

### 5.5 Evaluation

One evaluation per clip initially, editable by the user. Fields: id, clip_id, six optional 0–10 scores, weighted_score, decision (unreviewed/selected/rejected/maybe), notes, reviewed_at, rubric_version, optional blind_review_session_id.

Rubric weights: story/context 25%, hook 20%, framing 20%, captions 15%, ending 10%, editing effort 10%. Calculate weighted score only when all six scores exist. Missing values are not zero. Decision is independent of score.

### 5.6 Blind review

Blind review is a presentation/session concern. Store a session and opaque per-session clip labels. The API must omit engine identity until the user submits ratings for the session or explicitly ends it. Do not rely on CSS-only hiding. Database provenance remains intact.

---

## 6. SQLite persistence

Use SQLAlchemy 2.x with SQLite. Choose one migration approach in the first database milestone: Alembic or a small versioned SQL migration runner. Do not maintain both.

Minimum tables:

- sources
- processing_jobs
- engine_executions
- clips
- evaluations
- blind_review_sessions
- blind_review_items
- runner_lease

Indexes: jobs(status, created_at), executions(job_id, sequence_number), executions(status, started_at), clips(source_id, created_at), clips(job_id), clips(execution_id), evaluations(clip_id).

Connection settings:

- Enable WAL mode at initialization.
- Enable foreign keys on every connection.
- Set a bounded busy_timeout (initial suggestion: 5000 ms).
- Use explicit short transactions for claims and state transitions.
- Never hold a DB transaction while running an engine, polling HTTP, transferring media, or invoking FFmpeg.
- Do not share SQLAlchemy sessions across threads or processes.
- Handle transient busy/locked errors with bounded retry.
- Back up through SQLite's backup API or after a safe checkpoint; do not copy only the live main DB file while WAL writes are active.

The API and runner may both write, but the runner alone owns execution progression. SQLite is the durable queue and source of truth; an in-memory queue is never authoritative.

---

## 7. Filesystem layout and safety

Default root: D:/youtube-clippings/data (configurable).

~~~text
data/
  app.db
  sources/<source_id>/original.<ext>
  sources/<source_id>/source.json
  jobs/<job_id>/request.json
  jobs/<job_id>/executions/<execution_id>/
    config.snapshot.json
    raw/
    logs/
    scratch/
    outputs/
  clips/<clip_id>.<ext>
  thumbnails/
  tmp/
  backups/
~~~

Rules:

- Keep original source bytes unchanged.
- Isolate each execution's workspace.
- Use generated IDs for filenames; never use untrusted titles as paths.
- Write outputs to a temporary file on the destination filesystem, close/flush, validate, then atomically rename to the final path.
- Never overwrite an existing clip.
- Preserve raw engine responses, snapshots, and logs.
- Delete only known scratch paths after completion; do not automatically delete sources, clips, raw output, or logs in v1.
- Resolve and confine paths to configured data/engine roots. Reject traversal and unexpected symlinks where relevant.
- Use subprocess argument arrays with shell=False.
- Check free space when practical; do not invent a quota before usage is understood.

---

## 8. Source ingestion and probing

Initial input methods: browser upload, controlled local-file registration, and authorized YouTube URL download through yt-dlp.

Ingestion flow:

1. Validate extension, configured size limit, and readable input.
2. Stream/copy/download into a unique temporary path under data/tmp.
3. Calculate SHA-256.
4. Run configured FFprobe; require a readable video stream and positive duration.
5. Atomically move to sources/<source_id>/original.<ext>.
6. Insert metadata in SQLite.
7. If the hash already exists, discard the duplicate temporary copy and return the existing source.

If DB persistence fails after file publication, retain enough information to reconcile the orphan at startup; do not delete the only copy.

Do not pass arbitrary user URLs directly to FFmpeg. URL ingestion is a controlled yt-dlp subprocess with validated URL schemes, generated output path, timeout, bounded logs, and cancellation. Store canonical video ID/source URL separately from signed media URLs. Never log cookies or authorization headers.

---

## 9. Engine adapter contract

Use a small common asynchronous interface. Blocking SDK/HTTP operations may run in a worker thread, but subprocess lifecycle and cancellation must be explicitly supervised.

Conceptual contract:

~~~python
class EngineAdapter(Protocol):
    key: str

    async def check_available(self) -> EngineAvailability: ...
    async def prepare(self, context: ExecutionContext) -> PreparedEngine: ...
    async def execute(
        self, context: ExecutionContext, prepared: PreparedEngine
    ) -> EngineRunResult: ...
    async def cancel(self, execution_id: str) -> CancelResult: ...
    async def cleanup(
        self, context: ExecutionContext, prepared: PreparedEngine | None
    ) -> CleanupResult: ...
~~~

ExecutionContext contains source ID/path/hash/probe metadata, job and execution IDs, isolated workspace paths, resolved engine config, timeout, optional transcript artifact and provenance, cancellation token, and logger.

The source is read-only to adapters. If an engine requires a copy or specific filename, create it in the execution workspace and record its hash.

EngineRunResult contains engine identity/version, process or remote task IDs, timestamps/duration, terminal status/failure class, output artifact descriptors, raw response/log references, and cleanup outcome. Partial valid outputs may accompany a failed execution and must be preserved.

Availability states:

- AVAILABLE: configured and health-checked.
- UNAVAILABLE: missing path/configuration, wrong revision, endpoint unreachable, or failed health check.
- DISABLED: intentionally disabled.
- DEGRADED: usable but optional capability missing (e.g. shared transcript input).

Compare mode records unavailable/skipped executions and continues with remaining engines.

### 9.1 Transcript provenance

A normalized transcript artifact records segments with source time offsets, text, language if known, origin (user, engine ASR, or application ASR), model/version, and SHA-256.

Phase 1 does not prove all three engines accept the same transcript format. Therefore:

- OpenShorts: use the tested external transcript input when available; otherwise use its tested local-ASR path. Record which.
- Clips Kitty: record the transcript produced/consumed by the pinned profile. Shared transcript injection is capability-dependent and must be verified.
- SupoClip: Phase 1C used its own local Whisper transcription; treat as engine-owned unless a supported external input is proven.

Never claim a fair same-transcript comparison unless identical transcript content/timing was actually supplied. Show transcript provenance in results.

---

## 10. Engine-specific integration

### 10.1 Clips Kitty — local API

- Use only the Phase 1-qualified local CPU profile initially.
- Observed API address is loopback 127.0.0.1:8765; configurable, loopback-only by default.
- Reinspect the pinned checkout to confirm exact startup command, health route, task submission/polling/cancellation routes, output retrieval, and shutdown behavior before coding.
- Adapter checks health before submission.
- If adapter-managed, launch with explicit working directory/environment, capture logs, and track the process tree. If externally managed, never terminate it.
- Record whether the service was already running or launched by the application.
- Model bridge/server lifecycle is separate from API lifecycle. Stop private model processes after execution unless a later explicit keep-warm option is approved.
- Detect port conflicts; do not silently bind to all interfaces or select an unconfigured port.
- On cancellation/timeout, request native cancellation if supported, then terminate owned processes and verify cleanup.

The exact API contract is an implementation discovery item, not guessed in this LLD.

### 10.2 OpenShorts — native Windows CLI

- Use the reviewed bounded Windows CLI profile, not an unqualified full API/cloud deployment.
- Create an isolated checkout from exact upstream base 28be61e92f478393bf387108ba88b9c491bb66f2. Verify the reviewed patch hash, apply it, and verify the resulting tree/commit before use.
- Invoke the configured Python interpreter explicitly; do not rely on system Python or ambient PATH.
- Pass source path, fresh output directory, media tool paths, model paths, and transcript/ASR options using argument arrays.
- Use CPU mode and one clip worker initially.
- The reviewed overall deadline is 420 seconds; make configurable but do not increase without evidence.
- Use the reviewed launcher-managed llama.cpp server and Windows Job Object lifecycle. Do not spawn an untracked model server from the application.
- An unreadable supplied transcript is a hard failure. Record external-transcript vs local-ASR mode.
- A successful process exit is not enough: discover outputs, FFprobe, full FFmpeg decode, and register validated clips.
- Cancellation must stop the owned launcher/process tree and verify no descendant/provider listener remains.
- Every retry uses a fresh output directory; preserve previous artifacts.

The accepted smoke produced a 25.1-second 1080×1920 H.264/AAC clip from the synthetic input. This establishes narrow technical feasibility, not editorial quality or all OpenShorts features.

### 10.3 SupoClip — optional remote Linux adapter

- Disabled by default; requires an explicitly configured Linux endpoint and authentication secret supplied through environment.
- No local Docker/WSL2 setup is assumed or required.
- The remote deployment owns PostgreSQL, Redis, ARQ, model runtime, and SupoClip lifecycle. The local adapter does not start/stop shared remote services.
- Adapter uploads the canonical source, verifies remote source hash where supported, submits a task, polls with bounded backoff, downloads outputs to a local temporary path, validates locally, and records remote task IDs.
- Use authenticated requests; never place tokens in URLs or logs.
- Missing/unreachable endpoint reports UNAVAILABLE and does not block other engines.
- Remote cancellation is best-effort unless the service confirms it. If task state remains unknown after the deadline, report CANCEL_UNCONFIRMED and retain remote task reference.
- Do not provision a Linux deployment automatically as part of the initial application milestone.

Phase 1C took approximately 296 seconds from task submission through clip retrieval. It recorded two 60-second edge-review timeouts and retained resolved edges as fallback. Preserve this limitation in execution notes.

### 10.4 Licensing

- Clips Kitty core is AGPL-3.0-or-later; the separate MIT SDK does not replace the core license.
- OpenShorts core and cloud directory have different licensing; do not pull separately licensed cloud components into the local CLI profile.
- SupoClip uses a noncommercial source license. Confirm terms before team, client, company, or broader commercial use.
- Retain engine license/revision references in the engine manifest. This document is not legal advice.

---

## 11. Process supervision, ports, and resource policy

Every application-owned child process must be tracked by execution ID: executable, redacted arguments, working directory, PID/creation time, start/end, exit code, ownership mode, and cleanup outcome.

On Windows, use a real process-tree containment mechanism. The reviewed OpenShorts launcher uses a Win32 Job Object with kill-on-close. For other child processes, implement a Windows Job Object supervisor or a reviewed equivalent; killing only the parent PID is insufficient. On Linux runner hosts, use process groups/sessions. Do not create a fake fcntl shim.

Port policy:

- Main API: 127.0.0.1:8080.
- Clips Kitty observed API: 127.0.0.1:8765.
- OpenShorts private model server: loopback, dynamically allocated or explicitly checked free port passed to its launcher.
- SupoClip: configured remote endpoint only.
- Port conflict is a typed failure. Never solve it by binding to all network interfaces.
- Record actual endpoint and whether service is owned or external.

Resource defaults: one active job, one active engine, CPU-first, one render worker where configurable, no assumed GPU acceleration. Stop private model/engine processes after use when supported. Resource telemetry is useful but must not block core functionality.

---

## 12. Job orchestration and processing modes

### 12.1 Job creation and durable queue

API validates request and inserts the job plus its execution plan in one transaction. It returns 202 with job ID; it never invokes an engine in the request handler.

The processing_jobs table is the durable queue. Runner flow:

1. Acquire/renew a single-runner lease (owner UUID + heartbeat).
2. In a short BEGIN IMMEDIATE transaction, select the oldest eligible queued job.
3. Atomically claim it and set PREPARING/runner ownership.
4. Commit before external work.
5. Execute the plan sequentially.
6. Persist each state transition and artifact as it occurs.
7. Reconcile terminal job state.
8. Poll again after a short configurable delay.

A second runner must not claim work while the lease is valid. If a runner crashes, a replacement waits for lease expiry and reconciles nonterminal work before claiming new jobs. Never hold DB transactions during external work.

### 12.2 Job states

~~~text
QUEUED -> PREPARING -> RUNNING -> SUCCEEDED
                    |          -> PARTIAL_SUCCESS
                    |          -> FAILED
                    |          -> CANCELLING -> CANCELLED
                    |          -> INTERRUPTED
QUEUED -> CANCELLED
~~~

- SUCCEEDED: all required executions completed successfully.
- PARTIAL_SUCCESS: at least one execution produced valid clips and another failed or was unavailable.
- FAILED: no valid clips were produced.
- CANCELLED: user cancellation was confirmed and owned work reconciled.
- INTERRUPTED: process/machine stopped and outcome is not yet safely confirmed.

### 12.3 Execution states

~~~text
PENDING -> PREPARING -> RUNNING -> COLLECTING -> VALIDATING -> SUCCEEDED
                    |         |          |             -> PARTIAL_SUCCESS
                    |         |          -> FAILED / TIMED_OUT
                    |         -> CANCELLING -> CANCELLED / CANCEL_UNCONFIRMED
                    -> UNAVAILABLE / SKIPPED
~~~

Failure classes: CONFIGURATION_ERROR, UNAVAILABLE, PORT_CONFLICT, STARTUP_FAILURE, INPUT_REJECTED, ENGINE_CRASH, TIMEOUT, ZERO_OUTPUT, INVALID_OUTPUT, RESOURCE_EXHAUSTED, CANCELLED, CANCEL_UNCONFIRMED, UNKNOWN.

Editorial weakness is never a failure class.

### 12.4 Mode semantics

**Single:** run exactly one selected engine; job state follows its execution.

**Compare:** create one execution per selected engine in requested order; run sequentially; continue after failure/unavailability. Preserve each result independently. Final state is SUCCEEDED if all succeeded, PARTIAL_SUCCESS if some succeeded, otherwise FAILED.

**Fallback:** run engines in explicit priority order. Advance only after technical failure (crash, timeout, unavailable, zero valid clips, invalid output). Stop after the first technically successful execution with one or more valid clips. Preserve valid partial outputs from failed attempts. Never fallback because a human score is low.

**Shadow:** run primary first. Make primary clips available as soon as validated/persisted. Then run shadow engines sequentially. Shadow failure does not invalidate primary success. Show primary-result availability separately from overall shadow-comparison completion.

---

## 13. Cancellation, shutdown, and restart recovery

### 13.1 Cancellation

API writes cancel_requested_at and returns current status. Runner owns cancellation:

1. Stop scheduling further engines.
2. Signal active adapter.
3. Request engine-native cancellation where supported.
4. Wait a bounded grace period.
5. Terminate owned process tree if still active.
6. Verify cleanup where possible.
7. Reconcile already written outputs.
8. Mark cancelled only when outcome is known; otherwise CANCEL_UNCONFIRMED or INTERRUPTED.

Never delete partial outputs/logs. Do not mark cancellation complete merely because the API accepted the request.

### 13.2 Shutdown

Stop accepting new jobs. Persist shutdown intent. If an execution is active, request cooperative cancellation and wait the configured grace period, then terminate owned children. Persist known state and release runner lease. Never terminate externally managed services.

### 13.3 Restart reconciliation

At startup inspect nonterminal jobs/executions:

- If an owned process is confirmed gone, mark the attempt INTERRUPTED unless retained output can be safely validated and reconciled.
- Do not blindly resubmit remote tasks; query remote task state first.
- A retry creates a new execution attempt and workspace.
- Scan temporary/unreferenced artifacts; reconcile only when identity is clear, otherwise leave for inspection.
- Never overwrite an earlier attempt's artifacts.

---

## 14. Output normalization and validation

Each engine parser returns a common artifact descriptor: native artifact reference, optional title/description, optional source timestamps, optional transcript/caption and provenance, native metadata reference, and local path or remote download reference. Missing fields remain null.

For each candidate:

1. Verify file exists and is nonzero.
2. Run FFprobe; require readable video stream and positive duration.
3. Record dimensions, frame rate, codecs, duration, and audio presence.
4. Run full FFmpeg decode with error-on-invalid-data for the initial acceptance path.
5. Record aspect ratio and portrait/landscape orientation.
6. Missing audio is a warning unless a profile explicitly requires audio.
7. Apply configurable technical sanity limits without inventing editorial thresholds.
8. Calculate SHA-256.
9. Atomically publish and persist metadata.

A decodable landscape clip may remain technically valid with an orientation warning. Validation is not editorial scoring.

Preserve valid siblings if another output is invalid. Keep invalid artifact metadata and diagnostics under the execution. Preserve raw engine response even if parsing fails. Zero valid clips is a technical failure for fallback.

---

## 15. Comparison and evaluation

Group clips by source and job. If source start/end timestamps exist, calculate interval overlap and show timestamps. Clips without source timestamps remain reviewable but receive no fabricated overlap group. Use a simple configurable overlap threshold; tune only after actual comparisons.

Editorial rubric (0–10 each): story/context 25%, hook 20%, framing/speaker visibility 20%, caption accuracy 15%, ending/payoff 10%, editing effort 10%. Weighted score is computed only when all six fields exist. Store individual scores and rubric version. User decision (selected/rejected/maybe) is independent of weighted score.

Engineering metrics remain separate: elapsed time, success/failure class, attempt count, manual intervention, resource summary where available, transcript mode/provenance, engine/model revision. Do not auto-rank or auto-route in v1.

Blind review: opaque labels, server-side mapping, no engine name or identifying paths/metadata in response until ratings are submitted or session is ended. Provenance is never removed from storage.

---

## 16. API surface

Use versioned routes under /api/v1. Return Pydantic response models, not ORM objects. Errors contain stable code, message, and optional details.

| Method | Route | Purpose |
|---|---|---|
| GET | /health | API and DB health |
| GET | /engines | Engine availability and capabilities |
| POST | /sources/upload | Stream upload and register |
| POST | /sources/local | Controlled local-file registration |
| POST | /sources/youtube | Queue yt-dlp download/registration |
| GET | /sources | List sources |
| GET | /sources/{id} | Source detail |
| POST | /jobs | Create job; return 202 |
| GET | /jobs | List jobs |
| GET | /jobs/{id} | Job and execution status |
| POST | /jobs/{id}/cancel | Request cancellation |
| GET | /jobs/{id}/clips | List clips |
| GET | /clips/{id} | Clip metadata |
| GET | /clips/{id}/media | Serve media with HTTP byte ranges |
| PUT | /clips/{id}/evaluation | Create/update evaluation |
| POST | /review-sessions | Start blind review |
| GET | /review-sessions/{id} | Get blind review items |
| POST | /review-sessions/{id}/reveal | End/reveal review |

Local-file registration must not accept arbitrary remote clients or arbitrary filesystem paths. Bind to loopback and validate paths against configured import roots; upload-only is acceptable for the first UI increment.

Conceptual job request:

~~~json
{
  "source_id": "uuid",
  "mode": "compare",
  "engines": ["clips_kitty", "openshorts"],
  "primary_engine": null,
  "fallback_order": []
}
~~~

Validation: single requires exactly one engine; compare requires one or more unique engines; fallback requires a non-empty ordered list; shadow requires a primary engine. Reject unknown/duplicate keys. Return 202 only after DB commit.

Serve only registered clip paths after resolving and verifying they remain under the configured clips directory. Support Range requests for browser seeking. Never accept a caller-supplied media path.

---

## 17. Minimal UI

Initial screens:

1. Sources — upload/download/register; show duration, hash, and metadata.
2. New job — select source, mode, engines, primary/fallback order.
3. Jobs — show lifecycle state and per-engine progress.
4. Results — play clips, compare outputs, show technical metadata and transcript provenance.
5. Evaluation — rubric, notes, selected/rejected/maybe.
6. Blind review — add after normal evaluation works.

Use straightforward HTML templates and small JavaScript fetch calls. Poll job status every few seconds initially; WebSockets/SSE are unnecessary for v1. No dashboard or analytics charts in the first increment.

---

## 18. Logging and diagnostics

Structured logs include timestamp, level, job ID, execution ID, engine key, and event. Each execution retains engine stdout/stderr logs.

Never log tokens, cookies, authorization headers, signed URLs, full environment dumps, or source content. Record job claim, engine prepare/start, remote task ID, progress, output discovery, validation, cancellation, cleanup, and terminal state.

Expose concise application/DB health and engine availability. Do not expose arbitrary environment values or sensitive local paths through API responses.

---

## 19. Retry and error policy

- Configuration/unavailable errors are not automatically retried.
- Startup failure may receive one bounded retry only if plausibly transient and no output exists.
- Engine execution retries default to zero.
- Timeout is technical failure; preserve already collected valid clips.
- Invalid outputs are recorded; valid siblings remain.
- Remote polling/network failures may retry with bounded backoff inside the job deadline.
- Never blindly resubmit an ambiguous remote task without idempotency or task lookup.
- Each retry gets a new execution attempt, workspace, and immutable snapshot.
- Never overwrite prior artifacts.

---

## 20. Security and local-only assumptions

Bind the API and local engine services to loopback by default. Do not expose to LAN without explicit configuration and separate review. Keep tokens in environment/OS secret storage. Validate uploads and paths, confine access to configured roots, use subprocess argument arrays with shell=False, enforce request limits/timeouts, and serve only registered files.

Treat engine outputs, transcripts, and generated text as untrusted; escape them in the UI. Never execute commands or paths returned by an engine. No user-account system or enterprise authentication stack is required initially.

---

## 21. Implementation sequence

Implement in small verified increments, not as one large build.

### Milestone 1 — Skeleton/configuration
FastAPI entry point, validated settings, data-root initialization, start/stop scripts, health endpoint, minimal UI shell. Verify loopback startup and clean shutdown.

### Milestone 2 — SQLite/source management
Database initialization, WAL/foreign keys/busy timeout, migrations, upload/local registration, SHA-256, FFprobe metadata, duplicate handling, atomic source publication. Verify persistence across restart.

### Milestone 3 — Durable jobs/runner
Job/execution schema, state transitions, single-runner lease, durable claim, cancellation persistence, restart reconciliation. Verify only one job executes and API remains responsive.

### Milestone 4 — Clips Kitty
Reinspect pinned checkout and Phase 1 artifacts. Confirm launch/health/task/poll/cancel/output/stop contract. Implement ownership and port checks. Run a real local source, validate output, prove cleanup/no process or port leak.

### Milestone 5 — OpenShorts
Provision pinned checkout, verify/apply reviewed patch, implement bounded CLI and process supervision. Test external transcript and local ASR separately. Validate output, cancellation, and no orphan process/listener.

### Milestone 6 — SupoClip remote adapter
Only when a Linux endpoint exists. Implement authenticated upload/task polling/output download/cancellation. Until configured, verify clean UNAVAILABLE behavior. Do not install Docker/WSL2 on the workstation for this milestone.

### Milestone 7 — Orchestration and clip management
Implement single/compare first, then fallback/shadow. Preserve partial outputs. Add normalization, validation, media serving with byte ranges.

### Milestone 8 — Evaluation UI
Add rubric, notes, decisions, comparison grouping, then blind review. Keep engineering metrics separate.

Use focused tests and runtime checks proportional to each change. Do not run a full three-engine end-to-end suite after every small edit. At milestone completion report commit, changed files, validation, and limitations for review.

---

## 22. Initial release acceptance criteria

1. API and runner start/stop locally without Docker or WSL2.
2. Sources can be ingested, hashed, probed, and reused.
3. Duplicate source content is detected by SHA-256.
4. Jobs persist and recover sensibly after restart.
5. Only one runner and one active engine execute at a time.
6. API remains responsive during engine work.
7. Clips Kitty and OpenShorts use their pinned Phase 1-qualified profiles or report clear UNAVAILABLE status if setup is absent.
8. SupoClip is optional and cannot block local engines when unconfigured.
9. Each execution retains immutable config/version/transcript provenance and logs/raw output.
10. Compare continues after one engine fails and preserves other results.
11. Fallback advances only on technical failure.
12. Shadow exposes primary results before shadow completion.
13. Playable clips pass FFprobe and full decode validation.
14. Valid clips are retained regardless of editorial quality.
15. User can browse/play clips and save manual evaluations.
16. Media serving is path-confined and supports byte ranges.
17. Cancellation/shutdown reconcile owned child processes and do not falsely report success.
18. Native local path requires no paid API, cloud subscription, PostgreSQL, Redis, or distributed infrastructure.

---

## 23. Open items for review (not hidden assumptions)

1. **Clips Kitty contract:** Confirm exact start command, health route, task submission/poll/cancel routes, output retrieval, and shutdown from the pinned Phase 1 checkout before implementing its adapter.
2. **OpenShorts patch provenance:** Confirm checked-in patch hash and tested port commit against pinned upstream base when provisioning. Fail closed if patch does not apply cleanly.
3. **Shared transcript support:** Phase 1 does not prove a common transcript input across all three engines. Expose provenance; do not promise equivalent transcript input.
4. **SupoClip remote contract:** No remote endpoint currently exists. Finalize request/auth/task schema against an actual Linux deployment; until then implement availability behavior only.
5. **UI mechanism:** Serve static HTML from FastAPI initially; reassess only if complexity warrants a separate frontend.
6. **Migration mechanism:** Choose Alembic or a small versioned SQL runner in Milestone 2.
7. **Resource budget:** Inventory is a snapshot; use conservative defaults and adjust only from observed workload.

Items 1–4 must be resolved before the corresponding adapter is considered complete. They do not require inventing behavior in this design.

---

**End of LLD v0.1.0 — DRAFT / READY FOR INDEPENDENT REVIEW**
