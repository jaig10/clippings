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

INSERT INTO sources_new
SELECT
    id,
    original_name,
    CASE WHEN source_type = 'youtube' THEN 'youtube_download' ELSE source_type END,
    source_reference,
    stored_path,
    sha256,
    size_bytes,
    duration_seconds,
    width,
    height,
    has_video,
    has_audio,
    video_codec,
    audio_codec,
    frame_rate,
    category,
    status,
    created_at
FROM sources;

DROP TABLE sources;
ALTER TABLE sources_new RENAME TO sources;
CREATE INDEX ix_sources_created_at ON sources(created_at, id);
