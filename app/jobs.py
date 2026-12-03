from datetime import UTC, datetime
from hashlib import sha256
import json
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from typing import Literal

from .diagnostics import IntakeError
from .job_plan import execution_plan

JOB_TRANSITIONS = {
    "QUEUED": {"PREPARING", "CANCELLING"},
    "PREPARING": {"RUNNING", "CANCELLING", "FAILED", "INTERRUPTED"},
    "RUNNING": {"SUCCEEDED", "PARTIAL_SUCCESS", "FAILED", "CANCELLING", "INTERRUPTED"},
    "CANCELLING": {"CANCELLED", "CANCEL_UNCONFIRMED", "INTERRUPTED"},
}
EXECUTION_TRANSITIONS = {
    "PENDING": {"PREPARING", "CANCELLING", "SKIPPED", "INTERRUPTED"},
    "PREPARING": {"RUNNING", "FAILED", "CANCELLING", "INTERRUPTED", "UNAVAILABLE"},
    "RUNNING": {"COLLECTING", "FAILED", "TIMED_OUT", "CANCELLING", "INTERRUPTED", "UNAVAILABLE"},
    "COLLECTING": {"VALIDATING", "FAILED", "CANCELLING", "INTERRUPTED"},
    "VALIDATING": {"SUCCEEDED", "PARTIAL_SUCCESS", "FAILED", "TIMED_OUT", "CANCELLING", "INTERRUPTED"},
    "CANCELLING": {"CANCELLED", "CANCEL_UNCONFIRMED", "INTERRUPTED"},
}
ACTIVE_JOBS = "('QUEUED','PREPARING','RUNNING','CANCELLING')"
RETRYABLE = {"FAILED", "PARTIAL_SUCCESS", "TIMED_OUT", "UNAVAILABLE", "INTERRUPTED", "CANCEL_UNCONFIRMED"}


def utc_stamp():
    return datetime.now(UTC).isoformat()


def json_value(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=64)
    mode: Literal["single", "compare", "fallback", "shadow"]
    engines: list[str] = Field(default_factory=list, max_length=4)
    primary_engine: str | None = None
    fallback_order: list[str] = Field(default_factory=list, max_length=4)


class RetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    all: bool = False


class ExecutionView(BaseModel):
    id: str
    engine_key: str
    role: str
    status: str
    attempt_number: int
    sequence_number: int
    started_at: str | None
    finished_at: str | None
    failure_class: str | None
    error_code: str | None
    error_message: str | None
    process_exit_code: int | None
    duration_seconds: float | None = None
    engine_version: str | None = None
    adapter_version: str | None = None
    transcript_source: str | None = None
    transcript_sha256: str | None = None


class JobView(BaseModel):
    id: str
    source_id: str
    parent_job_id: str | None
    mode: str
    status: str
    category_snapshot: str
    primary_status: str | None
    primary_finished_at: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    cancel_requested_at: str | None
    cancelled_at: str | None
    error_code: str | None
    error_message: str | None
    executions: list[ExecutionView] = Field(default_factory=list)


def row(connection, query, **parameters):
    return connection.execute(text(query), parameters).mappings().first()


def rows(connection, query, **parameters):
    return list(connection.execute(text(query), parameters).mappings())


def job_view(connection, job):
    return {
        **job, "executions": rows(connection,
            "SELECT * FROM engine_executions WHERE job_id=:job_id ORDER BY sequence_number",
            job_id=job["id"]),
    }


def get_job(connection, job_id):
    job = row(connection, "SELECT * FROM processing_jobs WHERE id=:id", id=job_id)
    if job is None:
        raise IntakeError("JOB_NOT_FOUND", "The job was not found.", 404)
    return job


def list_jobs(db, source_id=None):
    with db.read() as session:
        if source_id is None:
            jobs = rows(session, "SELECT * FROM processing_jobs ORDER BY created_at DESC,id DESC")
        else:
            jobs = rows(session, """
                SELECT * FROM processing_jobs WHERE source_id=:source_id ORDER BY created_at DESC,id DESC
            """, source_id=source_id)
        return [job_view(session, job) for job in jobs]


def engine_snapshot(engine, settings, source):
    if engine == "fixture":
        if not settings.runtime.fixture_enabled:
            raise IntakeError("UNAVAILABLE", "The controlled fixture is not enabled.", 422)
        return "controlled-fixture-1", {
            "fixture_realtime": settings.runtime.fixture_realtime,
            "fixture_timeout_seconds": settings.runtime.fixture_timeout_seconds,
        }
    if engine == "clips_kitty":
        from .clips_kitty import build_clips_kitty_snapshot, verify_clips_kitty_settings
        version = verify_clips_kitty_settings(settings)
        return version, build_clips_kitty_snapshot(settings, version)
    from .openshorts import PORT_COMMIT, openshorts_snapshot
    return PORT_COMMIT, openshorts_snapshot(settings.engines.openshorts, source)


def enqueue(connection, request: JobRequest, key, settings, parent_id=None):
    plan = execution_plan(request)
    source = row(connection, "SELECT * FROM sources WHERE id=:id", id=request.source_id)
    if source is None:
        raise IntakeError("SOURCE_NOT_FOUND", "Source was not found.", 404)
    payload = request.model_dump()
    payload["engines"] = [engine for engine, _ in plan]
    fingerprint = sha256(json_value(payload).encode()).hexdigest()
    if key is not None:
        existing = row(connection, "SELECT * FROM processing_jobs WHERE idempotency_key=:key", key=key)
        if existing is not None:
            if existing["request_fingerprint"] != fingerprint or existing["parent_job_id"] != parent_id:
                raise IntakeError("IDEMPOTENCY_CONFLICT", "The idempotency key is in use.", 409)
            return job_view(connection, existing)
    duplicate = row(connection, f"""
        SELECT id FROM processing_jobs WHERE request_fingerprint=:fingerprint AND status IN {ACTIVE_JOBS}
    """, fingerprint=fingerprint)
    if duplicate is not None:
        raise IntakeError("ACTIVE_JOB_EXISTS", "An equivalent active job exists.", 409, job_id=duplicate["id"])

    job_id = str(uuid4())
    connection.execute(text("""
        INSERT INTO processing_jobs
            (id,source_id,parent_job_id,mode,status,category_snapshot,requested_engines_json,primary_engine,
             fallback_order_json,created_at,idempotency_key,request_fingerprint,request_snapshot_json)
        VALUES (:id,:source,:parent,:mode,'QUEUED',:category,:engines,:primary,:fallback,:created,:key,:fingerprint,:snapshot)
    """), dict(id=job_id, source=source["id"], parent=parent_id, mode=request.mode, category=source["category"],
               engines=json_value(payload["engines"]), primary=request.primary_engine,
               fallback=json_value(request.fallback_order), created=utc_stamp(), key=key,
               fingerprint=fingerprint, snapshot=json_value({**payload, "category": source["category"],
                    "source_sha256": source["sha256"]})))
    snapshot = {
        "source_sha256": source["sha256"],
        "ffprobe_path": str(settings.media.ffprobe_path),
        "ffmpeg_path": str(settings.media.ffmpeg_path),
        "probe_timeout_seconds": settings.media.probe_timeout_seconds,
        "decode_timeout_seconds": settings.media.decode_timeout_seconds,
        "decode_threads": settings.media.decode_threads,
    }
    for sequence, (engine, role) in enumerate(plan, 1):
        try:
            version, profile = engine_snapshot(engine, settings, source)
        except IntakeError as exc:
            if request.mode == "single" or exc.code not in {"UNAVAILABLE", "INPUT_REJECTED"}:
                raise
            version, profile = None, {"engine_unavailable": str(exc)}
        connection.execute(text("""
            INSERT INTO engine_executions
                (id,job_id,engine_key,role,attempt_number,sequence_number,status,engine_version,adapter_version,
                 immutable_config_snapshot_json)
            VALUES (:id,:job,:engine,:role,1,:sequence,'PENDING',:version,'1',:snapshot)
        """), dict(id=str(uuid4()), job=job_id, engine=engine, role=role, sequence=sequence, version=version,
                   snapshot=json_value({**snapshot, **profile})))
    return job_view(connection, get_job(connection, job_id))


def request_cancel(connection, job_id):
    job = get_job(connection, job_id)
    if job["status"] in JOB_TRANSITIONS:
        connection.execute(text("""
            UPDATE processing_jobs SET cancel_requested_at=COALESCE(cancel_requested_at,:now) WHERE id=:id
        """), {"now": utc_stamp(), "id": job_id})
    return job_view(connection, get_job(connection, job_id))


def retry_job(connection, job_id, retry_all, key, settings):
    parent = get_job(connection, job_id)
    if parent["status"] in JOB_TRANSITIONS:
        raise IntakeError("ACTIVE_JOB_EXISTS", "Retry requires a terminal parent job.", 409, job_id=job_id)
    executions = rows(connection, "SELECT * FROM engine_executions WHERE job_id=:id ORDER BY sequence_number", id=job_id)
    selected = [item["engine_key"] for item in executions if retry_all or item["status"] in RETRYABLE]
    if not selected:
        raise IntakeError("NOTHING_TO_RETRY", "No eligible failed execution; use all=true to rerun it.", 409)
    mode = parent["mode"]
    primary = parent["primary_engine"] if mode == "shadow" else None
    if mode == "shadow" and (len(selected) < 2 or primary not in selected):
        mode = "single" if len(selected) == 1 else "compare"
        primary = None
    return enqueue(connection, JobRequest(
        source_id=parent["source_id"], mode=mode, engines=selected, primary_engine=primary,
        fallback_order=selected if mode == "fallback" else [],
    ), key, settings, parent_id=job_id)
