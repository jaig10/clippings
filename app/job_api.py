from typing import Annotated

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel

from .diagnostics import IntakeError
from .jobs import JobRequest, JobView, RetryRequest, enqueue, get_job, job_view, list_jobs, request_cancel, retry_job, row, rows

api = APIRouter(prefix="/api/v1")
Key = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


class ClipView(BaseModel):
    id: str
    source_id: str
    job_id: str
    execution_id: str
    engine_key: str
    sha256: str
    size_bytes: int
    source_start_seconds: float | None
    source_end_seconds: float | None
    duration_seconds: float
    width: int
    height: int
    fps: float | None
    video_codec: str
    audio_codec: str | None
    has_audio: bool
    title: str | None
    description: str | None
    transcript_text: str | None
    validation_status: str
    validation_json: str
    created_at: str


@api.get("/engines")
def engines(request: Request):
    settings = request.app.state.storage.settings
    return [
        {"key": key, "enabled": config.enabled}
        for key, config in (("clips_kitty", settings.engines.clips_kitty), ("openshorts", settings.engines.openshorts))
    ] + ([{"key": "fixture", "enabled": True}] if settings.runtime.fixture_enabled else [])


@api.post("/jobs", status_code=202, response_model=JobView)
def submit(request: Request, job: JobRequest, key: Key = None):
    with request.app.state.db.write.begin() as session:
        result = enqueue(session, job, key, request.app.state.storage.settings)
    return result


@api.get("/jobs", response_model=list[JobView])
def jobs(request: Request):
    return list_jobs(request.app.state.db)


@api.get("/jobs/{job_id}", response_model=JobView)
def job(request: Request, job_id: str):
    with request.app.state.db.read() as session:
        return job_view(session, get_job(session, job_id))


@api.post("/jobs/{job_id}/cancel", status_code=202, response_model=JobView)
def cancel(request: Request, job_id: str):
    with request.app.state.db.write.begin() as session:
        return request_cancel(session, job_id)


@api.post("/jobs/{job_id}/retry", status_code=202, response_model=JobView)
def retry(request: Request, job_id: str, options: RetryRequest | None = None, key: Key = None):
    with request.app.state.db.write.begin() as session:
        return retry_job(session, job_id, bool(options and options.all), key, request.app.state.storage.settings)


@api.get("/jobs/{job_id}/clips", response_model=list[ClipView])
def job_clips(request: Request, job_id: str):
    with request.app.state.db.read() as session:
        get_job(session, job_id)
        return rows(session, "SELECT * FROM clips WHERE job_id=:id ORDER BY created_at,id", id=job_id)


@api.get("/sources/{source_id}/clips", response_model=list[ClipView])
def source_clips(request: Request, source_id: str):
    with request.app.state.db.read() as session:
        if row(session, "SELECT id FROM sources WHERE id=:id", id=source_id) is None:
            raise IntakeError("SOURCE_NOT_FOUND", "Source was not found.", 404)
        return rows(session, "SELECT * FROM clips WHERE source_id=:id ORDER BY created_at,id", id=source_id)


@api.get("/clips/{clip_id}", response_model=ClipView)
def clip(request: Request, clip_id: str):
    with request.app.state.db.read() as session:
        result = row(session, "SELECT * FROM clips WHERE id=:id", id=clip_id)
        if result is None:
            raise IntakeError("CLIP_NOT_FOUND", "The clip was not found.", 404)
        return result
