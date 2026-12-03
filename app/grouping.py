"""Reversible projections of exact duplicates and source-time overlap."""

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text

from .jobs import rows, utc_stamp

VERSION = "1"
OVERLAP_THRESHOLD = 0.50


def identity(*parts):
    return str(uuid5(NAMESPACE_URL, "/".join(("clippings", "candidate-group", VERSION, *parts))))


def projection(session, source, kind, key, members, created):
    group_id = identity(source, kind, *key)
    exact = kind == "exact_duplicate"
    session.execute(text("""
        INSERT INTO candidate_groups (id,source_id,group_type,algorithm_version,threshold,created_at)
        VALUES (:id,:source,:kind,:version,:threshold,:created)
        ON CONFLICT(id) DO NOTHING
    """), dict(id=group_id, source=source, kind=kind, version=VERSION,
               threshold=None if exact else OVERLAP_THRESHOLD, created=created))
    session.execute(text("""
        INSERT INTO candidate_group_members (id,group_id,clip_id,membership_reason,created_at)
        VALUES (:id,:group_id,:clip_id,:reason,:created)
        ON CONFLICT(group_id,clip_id) DO NOTHING
    """), [dict(id=identity(group_id, clip_id), group_id=group_id, clip_id=clip_id,
               reason="same_sha256" if exact else "interval_overlap", created=created) for clip_id in members])


def add_clip_to_groups(session, clip):
    source, clip_id, digest = clip["source_id"], clip["id"], clip["sha256"]
    peers = rows(session, """
        SELECT id,sha256,source_start_seconds,source_end_seconds
        FROM clips WHERE source_id=:source AND id!=:id
    """, source=source, id=clip_id)
    created = utc_stamp()
    identical = [item["id"] for item in peers if item["sha256"] == digest]
    if identical:
        projection(session, source, "exact_duplicate", [digest], [clip_id, *identical], created)
    start, end = clip["source_start_seconds"], clip["source_end_seconds"]
    if start is None or end is None or end <= start:
        return
    for other in peers:
        left, right = other["source_start_seconds"], other["source_end_seconds"]
        if left is None or right is None or right <= left:
            continue
        intersection = min(end, right) - max(start, left)
        union = max(end, right) - min(start, left)
        if intersection / union >= OVERLAP_THRESHOLD:
            pair = sorted((clip_id, other["id"]))
            projection(session, source, "source_overlap", pair, pair, created)


def backfill_groups(db):
    query = text("SELECT completed_at FROM candidate_group_projection WHERE algorithm_version=:version")
    with db.read() as session:
        if session.execute(query, {"version": VERSION}).scalar_one_or_none() is not None:
            return
    with db.write.begin() as session:
        if session.execute(query, {"version": VERSION}).scalar_one_or_none() is not None:
            return
        for clip in rows(session, """
            SELECT id,source_id,sha256,source_start_seconds,source_end_seconds
            FROM clips ORDER BY created_at,id
        """):
            add_clip_to_groups(session, clip)
        session.execute(text("""
            INSERT INTO candidate_group_projection (algorithm_version,completed_at) VALUES (:version,:stamp)
        """), dict(version=VERSION, stamp=utc_stamp()))


def source_groups(connection, source_id):
    groups = {}
    for item in rows(connection, """
        SELECT g.*,m.clip_id,m.membership_reason FROM candidate_groups g
        JOIN candidate_group_members m ON m.group_id=g.id
        WHERE g.source_id=:source ORDER BY g.created_at,g.id,m.clip_id
    """, source=source_id):
        group = groups.setdefault(item["id"], {
            **{key: item[key] for key in ("id", "source_id", "group_type", "algorithm_version", "threshold", "created_at")},
            "members": [],
        })
        group["members"].append({"clip_id": item["clip_id"], "reason": item["membership_reason"]})
    return list(groups.values())
