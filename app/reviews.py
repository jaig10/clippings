"""Manual editorial evaluations, blind sessions and registered clip playback."""

import os
import re
import secrets
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from .clips import confined_file
from .diagnostics import IntakeError
from .intake import CHUNK_BYTES, same_open_file
from .jobs import row, rows, utc_stamp

api = APIRouter()
RUBRIC = {"story": 25, "hook": 20, "framing": 20, "captions": 15, "ending": 10, "editing": 10}
RUBRIC_VERSION = "1"
NORMAL = "blind_review_session_id IS NULL"
BLIND = "blind_review_session_id = :session_id"
MEDIA_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska"}
Score = Annotated[int, Field(strict=True, ge=0, le=10)]


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    story: Score | None = None
    hook: Score | None = None
    framing: Score | None = None
    captions: Score | None = None
    ending: Score | None = None
    editing: Score | None = None
    decision: Literal["unreviewed", "selected", "rejected", "maybe"] = "unreviewed"
    notes: str = Field(default="", max_length=4000)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clip_ids: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(min_length=1, max_length=100)


def not_found():
    return IntakeError("NOT_FOUND", "The requested item was not found.", 404)


def clip_row(session, clip_id):
    item = row(session, "SELECT * FROM clips WHERE id=:clip_id", clip_id=clip_id)
    if item is None:
        raise not_found()
    return item


def evaluation_view(item):
    if item is None:
        return None
    fields = (*RUBRIC, "weighted_score", "decision", "notes", "reviewed_at", "rubric_version")
    return {key: item[key] for key in fields}


def evaluation_row(session, clip_id, session_id=None):
    condition = NORMAL if session_id is None else BLIND
    return row(session, f"SELECT * FROM evaluations WHERE clip_id=:clip_id AND {condition}",
               clip_id=clip_id, session_id=session_id)


def save_evaluation(session, clip_id, payload, session_id=None):
    scores = payload.model_dump()
    score = sum(scores[key] * weight for key, weight in RUBRIC.items()) / 100 if all(
        scores[key] is not None for key in RUBRIC
    ) else None
    current = evaluation_row(session, clip_id, session_id)
    values = {**scores, "weighted_score": score, "reviewed_at": utc_stamp(), "rubric_version": RUBRIC_VERSION}
    if current is None:
        columns = ", ".join(values)
        binds = ", ".join(f":{name}" for name in values)
        session.execute(text(f"""
            INSERT INTO evaluations (id,clip_id,blind_review_session_id,{columns})
            VALUES (:id,:clip_id,:session_id,{binds})
        """), dict(values, id=str(uuid4()), clip_id=clip_id, session_id=session_id))
    else:
        assignments = ", ".join(f"{name}=:{name}" for name in values)
        session.execute(text(f"UPDATE evaluations SET {assignments} WHERE id=:id"), dict(values, id=current["id"]))
    return evaluation_view(values)


def blind_session(session, session_id):
    current = row(session, "SELECT * FROM blind_review_sessions WHERE id=:id", id=session_id)
    if current is None:
        raise not_found()
    return current


def blind_item(session, session_id, label):
    item = row(session, """
        SELECT c.* FROM blind_review_items i
        JOIN blind_review_sessions s ON i.session_id=s.id
        JOIN clips c ON i.clip_id=c.id
        WHERE i.session_id=:id AND i.opaque_label=:label AND s.status='ACTIVE'
    """, id=session_id, label=label)
    if item is None:
        raise not_found()
    return item


def blind_view(session, current):
    session_id = current["id"]
    revealed = current["status"] == "REVEALED"
    items = []
    for clip in rows(session, """
        SELECT i.opaque_label, c.id, c.engine_key FROM blind_review_items i
        JOIN clips c ON i.clip_id=c.id WHERE i.session_id=:id ORDER BY i.position
    """, id=session_id):
        label = clip["opaque_label"]
        entry = {"label": label, "evaluation": evaluation_view(evaluation_row(session, clip["id"], session_id))}
        if revealed:
            entry.update(clip_id=clip["id"], engine_key=clip["engine_key"])
        else:
            entry["media_url"] = f"/media/blind-reviews/{session_id}/items/{label}"
        items.append(entry)
    return {**current, "items": items}


@api.get("/api/v1/clips/{clip_id}/evaluation")
def get_evaluation(request: Request, clip_id: str):
    with request.app.state.db.read() as session:
        clip_row(session, clip_id)
        return evaluation_view(evaluation_row(session, clip_id))


@api.put("/api/v1/clips/{clip_id}/evaluation")
def put_evaluation(request: Request, clip_id: str, payload: EvaluationInput):
    with request.app.state.db.write.begin() as session:
        clip_row(session, clip_id)
        return save_evaluation(session, clip_id, payload)


@api.post("/api/v1/review-sessions", status_code=201)
def create_review(request: Request, payload: ReviewInput):
    clip_ids = payload.clip_ids.copy()
    if len(set(clip_ids)) != len(clip_ids):
        raise IntakeError("INPUT_REJECTED", "Select each clip once.", 422)
    secrets.SystemRandom().shuffle(clip_ids)
    session_id = str(uuid4())
    with request.app.state.db.write.begin() as session:
        for clip_id in clip_ids:
            clip_row(session, clip_id)
        session.execute(text("""
            INSERT INTO blind_review_sessions (id,status,created_at) VALUES (:id,'ACTIVE',:created)
        """), dict(id=session_id, created=utc_stamp()))
        session.execute(text("""
            INSERT INTO blind_review_items (session_id,opaque_label,clip_id,position)
            VALUES (:session_id,:label,:clip_id,:position)
        """), [dict(session_id=session_id, label=secrets.token_urlsafe(18), clip_id=clip_id, position=position)
                for position, clip_id in enumerate(clip_ids)])
        return blind_view(session, blind_session(session, session_id))


@api.get("/api/v1/review-sessions/{session_id}")
def get_review(request: Request, session_id: str):
    with request.app.state.db.read() as session:
        return blind_view(session, blind_session(session, session_id))


@api.post("/api/v1/review-sessions/{session_id}/reveal")
def reveal_review(request: Request, session_id: str):
    with request.app.state.db.write.begin() as session:
        blind_session(session, session_id)
        session.execute(text("""
            UPDATE blind_review_sessions SET status='REVEALED',revealed_at=:stamp
            WHERE id=:id AND status='ACTIVE'
        """), dict(id=session_id, stamp=utc_stamp()))
        return blind_view(session, blind_session(session, session_id))


@api.put("/api/v1/review-sessions/{session_id}/items/{label}/evaluation")
def put_blind_evaluation(request: Request, session_id: str, label: str, payload: EvaluationInput):
    with request.app.state.db.write.begin() as session:
        clip = blind_item(session, session_id, label)
        return save_evaluation(session, clip["id"], payload, session_id)


def byte_range(value, size):
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", value.strip(), flags=re.IGNORECASE)
    if not match or not any(match.groups()):
        return None
    first, last = match.groups()
    if not first:
        count = int(last)
        return (max(0, size - count), size - 1) if count else None
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    return (start, end) if start <= end else None


class ClipStream(StreamingResponse):
    def __init__(self, file, start, length, **kwargs):
        self.file = file
        super().__init__(self.chunks(start, length), **kwargs)

    def chunks(self, start, remaining):
        self.file.seek(start)
        while remaining:
            block = self.file.read(min(remaining, CHUNK_BYTES))
            if not block:
                break
            remaining -= len(block)
            yield block

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.file.close()


def media_response(request, clip):
    root = request.app.state.storage.root
    file = None
    try:
        path = confined_file(root / "clips", root / clip["file_path"])
        content_type = MEDIA_TYPES[path.suffix.lower()]
        file = path.open("rb")
        size = os.fstat(file.fileno()).st_size
        if size != clip["size_bytes"] or not same_open_file(file, path):
            raise OSError("The published media changed.")
    except (OSError, IntakeError, ValueError, KeyError, RuntimeError) as exc:
        if file is not None:
            file.close()
        raise not_found() from exc
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    requested = request.headers.get("range")
    start, end = 0, size - 1
    status = 200
    if requested is not None:
        bounds = byte_range(requested, size)
        if bounds is None:
            file.close()
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
        start, end = bounds
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        status = 206
    length = end - start + 1
    headers["Content-Length"] = str(length)
    if request.method == "HEAD":
        file.close()
        return Response(status_code=status, media_type=content_type, headers=headers)
    return ClipStream(file, start, length, status_code=status, media_type=content_type, headers=headers)


@api.head("/api/v1/clips/{clip_id}/media", include_in_schema=False)
@api.get("/api/v1/clips/{clip_id}/media")
def clip_media(request: Request, clip_id: str):
    with request.app.state.db.read() as session:
        clip = clip_row(session, clip_id)
    return media_response(request, clip)


@api.head("/media/blind-reviews/{session_id}/items/{label}", include_in_schema=False)
@api.get("/media/blind-reviews/{session_id}/items/{label}")
def blind_media(request: Request, session_id: str, label: str):
    with request.app.state.db.read() as session:
        clip = blind_item(session, session_id, label)
    return media_response(request, clip)
