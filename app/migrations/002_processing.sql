CREATE TABLE processing_jobs (
    id TEXT PRIMARY KEY NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    parent_job_id TEXT REFERENCES processing_jobs(id),
    mode TEXT NOT NULL CHECK (mode IN ('single', 'compare', 'fallback', 'shadow')),
    status TEXT NOT NULL CHECK (status IN ('QUEUED', 'PREPARING', 'RUNNING', 'CANCELLING', 'SUCCEEDED',
        'PARTIAL_SUCCESS', 'FAILED', 'CANCELLED', 'CANCEL_UNCONFIRMED', 'INTERRUPTED')),
    category_snapshot TEXT NOT NULL,
    requested_engines_json TEXT NOT NULL,
    primary_engine TEXT,
    fallback_order_json TEXT NOT NULL,
    primary_status TEXT,
    primary_finished_at TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    cancel_requested_at TEXT,
    cancelled_at TEXT,
    runner_owner_uuid TEXT,
    runner_lease_epoch INTEGER,
    idempotency_key TEXT,
    request_fingerprint TEXT NOT NULL,
    error_code TEXT,
    error_message TEXT,
    request_snapshot_json TEXT NOT NULL
);

CREATE INDEX ix_processing_jobs_queue ON processing_jobs(status, created_at, id);

CREATE INDEX ix_processing_jobs_source ON processing_jobs(source_id, created_at, id);

CREATE UNIQUE INDEX uq_processing_jobs_idempotency_key ON processing_jobs(idempotency_key)
WHERE idempotency_key IS NOT NULL;

CREATE UNIQUE INDEX uq_processing_jobs_active_request ON processing_jobs(request_fingerprint)
WHERE status IN ('QUEUED', 'PREPARING', 'RUNNING', 'CANCELLING');

CREATE TABLE engine_executions (
    id TEXT PRIMARY KEY NOT NULL,
    job_id TEXT NOT NULL REFERENCES processing_jobs(id),
    engine_key TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('primary', 'shadow', 'fallback', 'compare')),
    attempt_number INTEGER NOT NULL CHECK (attempt_number >= 1),
    sequence_number INTEGER NOT NULL CHECK (sequence_number >= 1),
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PREPARING', 'RUNNING', 'COLLECTING', 'VALIDATING',
        'CANCELLING', 'SUCCEEDED', 'PARTIAL_SUCCESS', 'FAILED', 'TIMED_OUT', 'CANCELLED',
        'CANCEL_UNCONFIRMED', 'UNAVAILABLE', 'SKIPPED', 'INTERRUPTED')),
    engine_version TEXT,
    adapter_version TEXT,
    immutable_config_snapshot_json TEXT NOT NULL,
    transcript_source TEXT,
    transcript_sha256 TEXT,
    started_at TEXT,
    finished_at TEXT,
    duration_seconds REAL CHECK (duration_seconds >= 0),
    process_exit_code INTEGER,
    failure_class TEXT,
    error_code TEXT,
    error_message TEXT,
    raw_output_path TEXT,
    log_path TEXT,
    resource_summary_json TEXT,
    runner_owner_uuid TEXT,
    runner_lease_epoch INTEGER,
    UNIQUE (job_id, engine_key, attempt_number),
    UNIQUE (job_id, sequence_number)
);

CREATE INDEX ix_engine_executions_state ON engine_executions(status, started_at);

CREATE TABLE clips (
    id TEXT PRIMARY KEY NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    job_id TEXT NOT NULL REFERENCES processing_jobs(id),
    execution_id TEXT NOT NULL REFERENCES engine_executions(id),
    engine_key TEXT NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
    source_start_seconds REAL CHECK (source_start_seconds >= 0),
    source_end_seconds REAL CHECK (source_end_seconds >= source_start_seconds),
    duration_seconds REAL NOT NULL CHECK (duration_seconds > 0),
    width INTEGER NOT NULL CHECK (width > 0),
    height INTEGER NOT NULL CHECK (height > 0),
    fps REAL CHECK (fps > 0),
    video_codec TEXT NOT NULL,
    audio_codec TEXT,
    has_audio INTEGER NOT NULL CHECK (has_audio IN (0, 1)),
    title TEXT,
    description TEXT,
    transcript_text TEXT,
    validation_status TEXT NOT NULL CHECK (validation_status IN ('VALID', 'VALID_WITH_WARNINGS')),
    validation_json TEXT NOT NULL,
    raw_output_reference TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX ix_clips_source ON clips(source_id, created_at, id);

CREATE INDEX ix_clips_job ON clips(job_id);

CREATE INDEX ix_clips_execution ON clips(execution_id);

CREATE TABLE runner_lease (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    owner_id TEXT NOT NULL,
    lease_epoch INTEGER NOT NULL CHECK (lease_epoch > 0),
    heartbeat_at REAL NOT NULL,
    lease_expires_at REAL NOT NULL,
    process_id INTEGER NOT NULL,
    process_started_at TEXT NOT NULL,
    host_id TEXT NOT NULL
);
