CREATE TABLE sources (
    id TEXT PRIMARY KEY NOT NULL,
    original_name TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('upload', 'local_file')),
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

CREATE INDEX ix_sources_created_at ON sources(created_at, id);
