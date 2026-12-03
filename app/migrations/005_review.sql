CREATE TABLE blind_review_sessions (
    id TEXT PRIMARY KEY NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'REVEALED')),
    created_at TEXT NOT NULL,
    revealed_at TEXT,
    CHECK ((status = 'REVEALED') = (revealed_at IS NOT NULL))
);

CREATE TABLE blind_review_items (
    session_id TEXT NOT NULL REFERENCES blind_review_sessions(id),
    opaque_label TEXT NOT NULL,
    clip_id TEXT NOT NULL REFERENCES clips(id),
    position INTEGER NOT NULL CHECK (position >= 0),
    PRIMARY KEY (session_id, opaque_label),
    UNIQUE (session_id, clip_id),
    UNIQUE (session_id, position)
);

CREATE TABLE evaluations (
    id TEXT PRIMARY KEY NOT NULL,
    clip_id TEXT NOT NULL REFERENCES clips(id),
    blind_review_session_id TEXT,
    story INTEGER CHECK (story BETWEEN 0 AND 10),
    hook INTEGER CHECK (hook BETWEEN 0 AND 10),
    framing INTEGER CHECK (framing BETWEEN 0 AND 10),
    captions INTEGER CHECK (captions BETWEEN 0 AND 10),
    ending INTEGER CHECK (ending BETWEEN 0 AND 10),
    editing INTEGER CHECK (editing BETWEEN 0 AND 10),
    weighted_score REAL CHECK (weighted_score BETWEEN 0 AND 10),
    decision TEXT NOT NULL CHECK (decision IN ('unreviewed', 'selected', 'rejected', 'maybe')),
    notes TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    FOREIGN KEY (blind_review_session_id, clip_id) REFERENCES blind_review_items(session_id, clip_id)
);

CREATE UNIQUE INDEX uq_evaluations_normal_review ON evaluations(clip_id)
WHERE blind_review_session_id IS NULL;

CREATE UNIQUE INDEX uq_evaluations_blind_review ON evaluations(clip_id, blind_review_session_id)
WHERE blind_review_session_id IS NOT NULL;

CREATE TABLE candidate_groups (
    id TEXT PRIMARY KEY NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    group_type TEXT NOT NULL CHECK (group_type IN ('exact_duplicate', 'source_overlap')),
    algorithm_version TEXT NOT NULL,
    threshold REAL,
    created_at TEXT NOT NULL,
    CHECK ((group_type = 'exact_duplicate' AND threshold IS NULL)
            OR (group_type = 'source_overlap' AND threshold IS NOT NULL AND threshold > 0 AND threshold <= 1))
);

CREATE INDEX ix_candidate_groups_source ON candidate_groups(source_id);

CREATE TABLE candidate_group_projection (
    algorithm_version TEXT PRIMARY KEY NOT NULL,
    completed_at TEXT NOT NULL
);

CREATE TABLE candidate_group_members (
    id TEXT PRIMARY KEY NOT NULL,
    group_id TEXT NOT NULL REFERENCES candidate_groups(id) ON DELETE CASCADE,
    clip_id TEXT NOT NULL REFERENCES clips(id),
    membership_reason TEXT NOT NULL CHECK (membership_reason IN ('same_sha256', 'interval_overlap')),
    created_at TEXT NOT NULL,
    UNIQUE (group_id, clip_id)
);
