PRAGMA foreign_keys=OFF;

CREATE TABLE sources_new (
    id TEXT PRIMARY KEY NOT NULL,
    original_name TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('upload', 'local_file', 'youtube_download')),
    source_reference TEXT,
    stored_path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL UNIQUE CHECK(length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    size_bytes INTEGER NOT NULL CHECK(size_bytes > 0),
    duration_seconds REAL NOT NULL CHECK(duration_seconds > 0),
    width INTEGER NOT NULL CHECK(width > 0),
    height INTEGER NOT NULL CHECK(height > 0),
    has_video INTEGER NOT NULL CHECK(has_video = 1),
    has_audio INTEGER NOT NULL CHECK(has_audio IN (0, 1)),
    video_codec TEXT NOT NULL,
    audio_codec TEXT,
    frame_rate REAL CHECK(frame_rate > 0),
    category TEXT NOT NULL CHECK(category IN ('podcast', 'gaming', 'sports', 'educational', 'talking_head', 'other', 'unknown')),
    status TEXT NOT NULL CHECK(status = 'READY'),
    created_at TEXT NOT NULL
);

INSERT INTO sources_new SELECT * FROM sources;
DROP TABLE sources;
ALTER TABLE sources_new RENAME TO sources;
CREATE INDEX ix_sources_created_at ON sources(created_at, id);

CREATE TABLE source_ingestions (
    id TEXT PRIMARY KEY NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED', 'INTERRUPTED')),
    source_url TEXT NOT NULL,
    youtube_video_id TEXT,
    category TEXT NOT NULL CHECK (category IN ('podcast', 'gaming', 'sports', 'educational', 'talking_head', 'other', 'unknown')),
    temporary_path TEXT,
    source_id TEXT REFERENCES sources(id),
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
    log_path TEXT
);

CREATE INDEX ix_source_ingestions_queue ON source_ingestions(status, created_at, id);

CREATE UNIQUE INDEX uq_source_ingestions_idempotency_key ON source_ingestions(idempotency_key)
WHERE idempotency_key IS NOT NULL;

CREATE UNIQUE INDEX uq_source_ingestions_active_url ON source_ingestions(source_url)
WHERE status IN ('QUEUED', 'RUNNING');
