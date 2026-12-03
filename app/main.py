import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from .database import Database
from .diagnostics import IntakeError, configure_logging
from .grouping import backfill_groups, source_groups
from .ingestion_api import api as ingestion_routes
from .intake import StagedSource, Storage, copy_import, register, stage_source, verify_ffprobe
from .job_api import api as job_routes
from .jobs import JobView, list_jobs
from .reviews import api as review_routes
from .settings import Settings, load_settings
from .youtube import verify_yt_dlp

Category = Literal["podcast", "gaming", "sports", "educational", "talking_head", "other", "unknown"]
LOG = logging.getLogger("clippings.app")
UI = Path(__file__).with_name("ui")
SOURCE_SELECT = "SELECT * FROM sources"


class LocalSource(BaseModel):
    path: str = Field(min_length=1, max_length=32767)
    category: Category = "unknown"


class Source(BaseModel):
    id: str
    original_name: str
    source_type: str
    sha256: str
    size_bytes: int
    duration_seconds: float
    width: int
    height: int
    has_video: bool
    has_audio: bool
    frame_rate: float | None
    video_codec: str
    audio_codec: str | None
    category: Category
    status: Literal["READY"]
    created_at: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        configure_logging(settings.app.log_level)
        await run_in_threadpool(verify_ffprobe, settings.media.ffprobe_path)
        if settings.media.yt_dlp_path is not None:
            await run_in_threadpool(verify_yt_dlp, settings.media.yt_dlp_path)
        storage = Storage(settings)
        api.state.storage = storage
        db = Database(storage.root / "app.db")
        api.state.db = db
        try:
            db.migrate()
            backfill_groups(db)
            with db.read() as session:
                known = set(session.execute(text("SELECT stored_path FROM sources")).scalars())
            storage.reconcile(known)
            LOG.info("application_started")
            yield
        finally:
            db.close()
            LOG.info("application_stopped")

    api = FastAPI(title="YouTube Clippings", lifespan=lifespan)
    api.include_router(job_routes)
    api.include_router(ingestion_routes)
    api.include_router(review_routes)
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"],
                       www_redirect=False)
    api.mount("/assets", StaticFiles(directory=UI), name="assets")

    @api.middleware("http")
    async def protect_browser_writes(request: Request, call_next):
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if request.method in {"POST", "PUT"} and origin is not None and origin != expected:
            return JSONResponse({"error": {"code": "ORIGIN_NOT_ALLOWED", "message": "Use the local application page."}}, 403)
        return await call_next(request)

    @api.exception_handler(IntakeError)
    async def intake_error(_request: Request, exc: IntakeError):
        return JSONResponse(
            {"error": {"code": exc.code, "message": str(exc), "details": exc.details}}, exc.status,
        )

    @api.exception_handler(SQLAlchemyError)
    async def database_error(_request: Request, _exc: SQLAlchemyError):
        LOG.error("database_operation_failed")
        return JSONResponse({"error": {"code": "DATABASE_ERROR", "message": "SQLite operation failed."}}, 503)

    @api.get("/", include_in_schema=False)
    def shell():
        return FileResponse(UI / "index.html")

    @api.get("/api/v1/health")
    def health(request: Request):
        with request.app.state.db.read() as session:
            version = session.execute(text("PRAGMA user_version")).scalar_one()
            session.execute(text("SELECT id FROM sources LIMIT 1"))
        return {"status": "ok", "database": "ok", "schema_version": version}

    @api.get("/api/v1/sources", response_model=list[Source])
    def sources(request: Request):
        with request.app.state.db.read() as session:
            return list(session.execute(text(f"{SOURCE_SELECT} ORDER BY created_at DESC, id DESC")).mappings())

    def get_source(request: Request, source_id: str):
        with request.app.state.db.read() as session:
            row = session.execute(text(f"{SOURCE_SELECT} WHERE id = :id"), {"id": source_id}).mappings().first()
        if row is None:
            raise IntakeError("SOURCE_NOT_FOUND", "Source was not found.", 404)
        return row

    @api.get("/api/v1/sources/{source_id}", response_model=Source)
    def source(request: Request, source_id: str):
        return get_source(request, source_id)

    @api.get("/api/v1/sources/{source_id}/jobs", response_model=list[JobView])
    def source_jobs(request: Request, source_id: str):
        get_source(request, source_id)
        return list_jobs(request.app.state.db, source_id)

    @api.get("/api/v1/sources/{source_id}/candidate-groups")
    def candidate_groups(request: Request, source_id: str):
        get_source(request, source_id)
        with request.app.state.db.read() as session:
            return source_groups(session, source_id)

    @api.post("/api/v1/sources/upload", response_model=Source, status_code=201)
    async def upload(
        request: Request, response: Response, filename: str = Query(min_length=1, max_length=255),
        category: Category = "unknown",
    ):
        storage = request.app.state.storage
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/octet-stream":
            raise IntakeError("INPUT_REJECTED", "Upload raw video bytes as application/octet-stream.", 415)
        length = request.headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 20):
            raise IntakeError("INPUT_REJECTED", "The upload size header is invalid.", 400)
        expected = int(length) if length is not None else None
        stage = None
        try:
            stage = await run_in_threadpool(StagedSource, storage, filename, expected)
            async for chunk in request.stream():
                if chunk:
                    await run_in_threadpool(stage.append, chunk)
            if expected is not None and stage.size != expected:
                raise IntakeError("UPLOAD_INTERRUPTED", "The upload did not finish.", 400)
            row, inserted = await run_in_threadpool(register, request.app.state.db, stage, category, "upload", None)
        except ClientDisconnect as exc:
            LOG.warning("upload_interrupted")
            raise IntakeError("UPLOAD_INTERRUPTED", "The upload was disconnected.", 400) from exc
        except OSError as exc:
            LOG.error("upload_filesystem_error")
            raise storage.filesystem_error(exc) from exc
        finally:
            if stage is not None:
                await run_in_threadpool(stage.cleanup)
        response.status_code = 201 if inserted else 200
        return row

    @api.post("/api/v1/sources/register", response_model=Source, status_code=201)
    def import_source(request: Request, response: Response, body: LocalSource):
        storage = request.app.state.storage
        resolved = storage.import_path(body.path)
        try:
            with stage_source(storage, resolved.name) as stage:
                copy_import(stage, resolved, body.path)
                row, inserted = register(request.app.state.db, stage, body.category, "local_file", str(resolved))
        except OSError as exc:
            LOG.error("local_import_filesystem_error")
            raise storage.filesystem_error(exc) from exc
        response.status_code = 201 if inserted else 200
        return row

    return api
