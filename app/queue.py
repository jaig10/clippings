from contextlib import contextmanager
from dataclasses import dataclass
import logging
import os
import socket
import time
from uuid import uuid4

from sqlalchemy import text

from .grouping import add_clip_to_groups
from .intake import insert_or_reuse_source_row
from .jobs import EXECUTION_TRANSITIONS, JOB_TRANSITIONS, get_job, row, rows, utc_stamp
from .youtube import INGESTION_TRANSITIONS, get_ingestion

LOG = logging.getLogger("clippings.queue")


class LeaseUnavailable(RuntimeError):
    pass


class StaleLease(RuntimeError):
    pass


class CancellationRequested(RuntimeError):
    pass


@dataclass(frozen=True)
class Claim:
    job: dict
    execution: dict
    source: dict


class Queue:
    def __init__(self, db, lease_seconds):
        self.db = db
        self.lease_seconds = lease_seconds
        self.owner_id = str(uuid4())
        self.epoch = None

    def acquire(self):
        with self.db.write.begin() as session:
            now = time.time()
            previous = row(session, "SELECT * FROM runner_lease WHERE id=1")
            if previous and previous["lease_expires_at"] > now:
                raise LeaseUnavailable("Another Runner holds an unexpired SQLite lease.")
            epoch = (previous["lease_epoch"] if previous else 0) + 1
            session.execute(text("""
                INSERT INTO runner_lease
                    (id,owner_id,lease_epoch,heartbeat_at,lease_expires_at,process_id,process_started_at,host_id)
                VALUES (1,:owner,:epoch,:now,:expiry,:pid,:started,:host)
                ON CONFLICT(id) DO UPDATE SET owner_id=excluded.owner_id,lease_epoch=excluded.lease_epoch,
                    heartbeat_at=excluded.heartbeat_at,lease_expires_at=excluded.lease_expires_at,
                    process_id=excluded.process_id,process_started_at=excluded.process_started_at,host_id=excluded.host_id
            """), dict(owner=self.owner_id, epoch=epoch, now=now, expiry=now + self.lease_seconds,
                       pid=os.getpid(), started=utc_stamp(), host=socket.gethostname()))
        self.epoch = epoch
        return epoch

    def renew(self):
        with self.fenced() as session:
            now = time.time()
            session.execute(text("UPDATE runner_lease SET heartbeat_at=:now,lease_expires_at=:expiry WHERE id=1"),
                            {"now": now, "expiry": now + self.lease_seconds})

    def release(self):
        with self.db.write.begin() as session:
            session.execute(text("""
                UPDATE runner_lease SET lease_expires_at=0 WHERE id=1 AND owner_id=:owner AND lease_epoch=:epoch
            """), {"owner": self.owner_id, "epoch": self.epoch})

    @contextmanager
    def fenced(self, job_id=None, reject_cancel=False):
        with self.db.write.begin() as session:
            if row(session, """
                SELECT id FROM runner_lease
                WHERE id=1 AND owner_id=:owner AND lease_epoch=:epoch AND lease_expires_at>:now
            """, owner=self.owner_id, epoch=self.epoch, now=time.time()) is None:
                raise StaleLease("The Runner lease expired or changed ownership.")
            if reject_cancel and get_job(session, job_id)["cancel_requested_at"] is not None:
                raise CancellationRequested
            yield session

    @contextmanager
    def fenced_ingestion(self, ingestion_id, reject_cancel=False):
        with self.db.write.begin() as session:
            if row(session, """
                SELECT id FROM runner_lease
                WHERE id=1 AND owner_id=:owner AND lease_epoch=:epoch AND lease_expires_at>:now
            """, owner=self.owner_id, epoch=self.epoch, now=time.time()) is None:
                raise StaleLease("The Runner lease expired or changed ownership.")
            if reject_cancel and get_ingestion(session, ingestion_id)["cancel_requested_at"] is not None:
                raise CancellationRequested
            yield session

    def claim_next(self):
        with self.fenced() as session:
            job = row(session, """
                SELECT * FROM processing_jobs WHERE status='QUEUED' ORDER BY created_at,id LIMIT 1
            """)
            ingestion = row(session, """
                SELECT * FROM source_ingestions WHERE status='QUEUED' ORDER BY created_at,id LIMIT 1
            """)
            if job is None and ingestion is None:
                return None, None
            pick_ingestion = ingestion is not None and (
                job is None or (ingestion["created_at"], ingestion["id"]) < (job["created_at"], job["id"])
            )
            if pick_ingestion:
                ownership = dict(runner_owner_uuid=self.owner_id, runner_lease_epoch=self.epoch)
                if ingestion["cancel_requested_at"] is not None:
                    now = utc_stamp()
                    self._transition(
                        session, "source_ingestions", ingestion, "CANCELLED", INGESTION_TRANSITIONS,
                        {**ownership, "started_at": now, "finished_at": now, "cancelled_at": now,
                         "error_code": "CANCELLED", "error_message": "Cancelled before download started."},
                    )
                    return "ingestion_cancelled", dict(get_ingestion(session, ingestion["id"]))
                self._transition(
                    session, "source_ingestions", ingestion, "RUNNING", INGESTION_TRANSITIONS,
                    {**ownership, "started_at": utc_stamp()},
                )
                return "ingestion", dict(get_ingestion(session, ingestion["id"]))

            execution = self.pending_execution(session, job["id"])
            if execution is None:
                raise RuntimeError("Queued job has no execution plan.")
            source = row(session, "SELECT * FROM sources WHERE id=:id", id=job["source_id"])
            ownership = dict(runner_owner_uuid=self.owner_id, runner_lease_epoch=self.epoch, started_at=utc_stamp())
            self._transition(session, "processing_jobs", job, "PREPARING", JOB_TRANSITIONS, ownership)
            self._transition(session, "engine_executions", execution, "PREPARING", EXECUTION_TRANSITIONS, ownership)
            return "job", Claim(dict(job), dict(execution), dict(source))

    def claim(self):
        kind, item = self.claim_next()
        if kind == "job":
            return item
        return None

    def cancel_pending(self, job_id):
        with self.db.read() as session:
            return get_job(session, job_id)["cancel_requested_at"] is not None

    def transition(self, claim, job_status=None, execution_status=None, *,
                   error=None, elapsed=None, reject_cancel=False):
        with self.fenced(claim.job["id"], reject_cancel) as session:
            self._transition_claim(session, claim, job_status, execution_status, error, elapsed)
        LOG.info("processing_state_changed", extra={"fields": {
            "job_id": claim.job["id"], "execution_id": claim.execution["id"],
            "job_status": job_status, "execution_status": execution_status, "lease_epoch": self.epoch,
        }})

    @staticmethod
    def pending_execution(session, job_id):
        return row(session, """
            SELECT * FROM engine_executions WHERE job_id=:id AND status='PENDING' ORDER BY sequence_number LIMIT 1
        """, id=job_id)

    def start_attempt(self, claim):
        with self.fenced(claim.job["id"], reject_cancel=True) as session:
            job = get_job(session, claim.job["id"])
            self._transition_claim(session, claim, "RUNNING" if job["status"] == "PREPARING" else None,
                                   "RUNNING", None, None)

    def finish_attempt(self, claim, status, error, elapsed):
        job_id = claim.job["id"]
        with self.fenced(job_id, reject_cancel=True) as session:
            self._transition_claim(session, claim, None, status, error, elapsed)
            job = get_job(session, job_id)
            execution = row(session, "SELECT * FROM engine_executions WHERE id=:id", id=claim.execution["id"])
            self._record_primary(session, job, execution)
            next_attempt = self.pending_execution(session, job_id)
            # A completed engine that delivered usable clips wins fallback even if another candidate was invalid.
            winning_fallback = job["mode"] == "fallback" and (
                status == "SUCCEEDED" or (status == "PARTIAL_SUCCESS" and execution["process_exit_code"] == 0)
            )
            if next_attempt is not None and not winning_fallback:
                self._transition(session, "engine_executions", next_attempt, "PREPARING", EXECUTION_TRANSITIONS,
                                 dict(runner_owner_uuid=self.owner_id, runner_lease_epoch=self.epoch,
                                      started_at=utc_stamp()))
                return Claim(dict(job), dict(next_attempt), claim.source)

            if winning_fallback:
                self._finish_pending(session, job_id, "SKIPPED")
                overall = status
            else:
                attempts = rows(session, "SELECT status FROM engine_executions WHERE job_id=:id", id=job_id)
                valid = row(session, "SELECT id FROM clips WHERE job_id=:id LIMIT 1", id=job_id) is not None
                overall = "FAILED"
                if valid:
                    overall = "SUCCEEDED" if all(item["status"] == "SUCCEEDED" for item in attempts) else "PARTIAL_SUCCESS"
            if overall == "PARTIAL_SUCCESS" and error is None:
                error = ("ENGINE_PARTIAL", "One or more engine executions did not complete successfully.")
            self._transition_claim(session, claim, overall, None, error if overall != "SUCCEEDED" else None, elapsed)
        return None

    def terminate_job(self, claim, status, error, elapsed):
        with self.fenced(claim.job["id"]) as session:
            if status != "INTERRUPTED":
                self._transition_claim(session, claim, "CANCELLING", "CANCELLING", None, None)
            self._transition_claim(session, claim, status, status, error, elapsed)
            self._finish_pending(session, claim.job["id"], "INTERRUPTED" if status == "INTERRUPTED" else "SKIPPED")
            job = get_job(session, claim.job["id"])
            execution = row(session, "SELECT * FROM engine_executions WHERE id=:id", id=claim.execution["id"])
            self._record_primary(session, job, execution)

    def _finish_pending(self, session, job_id, status):
        for execution in rows(session, "SELECT * FROM engine_executions WHERE job_id=:id AND status='PENDING'", id=job_id):
            self._transition(session, "engine_executions", execution, status, EXECUTION_TRANSITIONS,
                             dict(finished_at=utc_stamp()))

    @staticmethod
    def _record_primary(session, job, execution):
        if job["mode"] == "shadow" and execution["role"] == "primary":
            session.execute(text("""
                UPDATE processing_jobs SET primary_status=:status,primary_finished_at=:stamp WHERE id=:id
            """), dict(id=job["id"], status=execution["status"], stamp=execution["finished_at"]))

    def _transition_claim(self, session, claim, job_status, execution_status, error, elapsed):
        if job_status is not None:
            job = get_job(session, claim.job["id"])
            changes = {}
            if job_status not in JOB_TRANSITIONS:
                changes["finished_at"] = utc_stamp()
                if job_status == "CANCELLED":
                    changes["cancelled_at"] = changes["finished_at"]
            if error:
                changes.update(error_code=error[0], error_message=error[1])
            self._transition(session, "processing_jobs", job, job_status, JOB_TRANSITIONS, changes)
        if execution_status is not None:
            execution = row(session, "SELECT * FROM engine_executions WHERE id=:id", id=claim.execution["id"])
            changes = {}
            if execution_status not in EXECUTION_TRANSITIONS:
                changes.update(finished_at=utc_stamp(), duration_seconds=elapsed)
            if error:
                changes.update(failure_class=error[0], error_code=error[0], error_message=error[1])
            self._transition(session, "engine_executions", execution, execution_status, EXECUTION_TRANSITIONS, changes)

    @staticmethod
    def _transition(session, table, current, target, transitions, changes):
        if target not in transitions.get(current["status"], ()):
            raise ValueError(f"Illegal {table} transition {current['status']} -> {target}.")
        values = {**changes, "status": target}
        assignments = ", ".join(f"{key}=:{key}" for key in values)
        session.execute(text(f"UPDATE {table} SET {assignments} WHERE id=:_id"), {**values, "_id": current["id"]})

    def paths(self, claim, raw, logs):
        with self.fenced(claim.job["id"], reject_cancel=True) as session:
            session.execute(text("""
                UPDATE engine_executions SET raw_output_path=:raw,log_path=:logs WHERE id=:id
            """), dict(raw=raw, logs=logs, id=claim.execution["id"]))

    def exit_code(self, claim, code):
        with self.fenced() as session:
            session.execute(text("UPDATE engine_executions SET process_exit_code=:code WHERE id=:id"),
                            {"code": code, "id": claim.execution["id"]})

    def transcript(self, claim, source, digest):
        with self.fenced(claim.job["id"], reject_cancel=True) as session:
            session.execute(text("""
                UPDATE engine_executions SET transcript_source=:source,transcript_sha256=:digest WHERE id=:id
            """), dict(source=source, digest=digest, id=claim.execution["id"]))

    def record_clip(self, claim, values):
        with self.fenced(claim.job["id"], reject_cancel=True) as session:
            execution = row(session, "SELECT status FROM engine_executions WHERE id=:id", id=claim.execution["id"])
            if execution["status"] != "VALIDATING":
                raise RuntimeError("Clip registration requires a validating execution.")
            self._insert_clip(session, values)

    def recover_clip(self, values):
        with self.fenced() as session:
            execution = row(session, """
                SELECT j.id AS job_id, s.id AS source_id, e.engine_key, e.started_at
                FROM engine_executions e
                JOIN processing_jobs j ON j.id = e.job_id
                JOIN sources s ON s.id = j.source_id
                WHERE e.id = :id
            """, id=values["execution_id"])
            if (execution is None or execution["started_at"] is None
                    or any(execution[key] != values[key] for key in ("job_id", "source_id", "engine_key"))):
                raise ValueError("receipt_database_relationship_mismatch")
            existing = rows(session, "SELECT * FROM clips WHERE id=:id OR file_path=:path",
                            id=values["id"], path=values["file_path"])
            if existing:
                if len(existing) != 1 or dict(existing[0]) != values:
                    raise ValueError("clip_id_or_path_conflict")
                return False
            self._insert_clip(session, values)
            return True

    @staticmethod
    def _insert_clip(session, values):
        names = ", ".join(values)
        bindings = ", ".join(f":{name}" for name in values)
        session.execute(text(f"INSERT INTO clips ({names}) VALUES ({bindings})"), values)
        add_clip_to_groups(session, values)

    def interrupted(self):
        with self.db.read() as session:
            return rows(session, "SELECT * FROM processing_jobs WHERE status IN ('PREPARING','RUNNING','CANCELLING')")

    def reconcile(self, job_id):
        error = ("INTERRUPTED", "Previous Runner stopped before recording a terminal outcome.")
        with self.fenced() as session:
            job = get_job(session, job_id)
            for execution in rows(session, "SELECT * FROM engine_executions WHERE job_id=:id", id=job_id):
                if execution["status"] not in EXECUTION_TRANSITIONS:
                    continue
                self._transition(session, "engine_executions", execution, "INTERRUPTED", EXECUTION_TRANSITIONS,
                                 dict(finished_at=utc_stamp(), failure_class=error[0],
                                      error_code=error[0], error_message=error[1]))
                updated = row(session, "SELECT * FROM engine_executions WHERE id=:id", id=execution["id"])
                self._record_primary(session, job, updated)
            self._transition(session, "processing_jobs", job, "INTERRUPTED", JOB_TRANSITIONS,
                             dict(finished_at=utc_stamp(), error_code=error[0], error_message=error[1]))

    def ingestion_cancel_pending(self, ingestion_id):
        with self.db.read() as session:
            return get_ingestion(session, ingestion_id)["cancel_requested_at"] is not None

    def ingestion_paths(self, ingestion_id, temporary_path, log_path):
        with self.fenced_ingestion(ingestion_id, reject_cancel=True) as session:
            session.execute(text("""
                UPDATE source_ingestions SET temporary_path=:temp, log_path=:logs WHERE id=:id
            """), dict(temp=temporary_path, logs=log_path, id=ingestion_id))

    def complete_ingestion(self, ingestion_id, status, *, source_id=None, error=None, reject_cancel=False):
        with self.fenced_ingestion(ingestion_id, reject_cancel=reject_cancel) as session:
            current = get_ingestion(session, ingestion_id)
            changes = {"finished_at": utc_stamp()}
            if status == "CANCELLED":
                changes["cancelled_at"] = changes["finished_at"]
            if source_id is not None:
                changes["source_id"] = source_id
            if error:
                changes.update(error_code=error[0], error_message=error[1])
            self._transition(session, "source_ingestions", current, status, INGESTION_TRANSITIONS, changes)
        LOG.info("ingestion_state_changed", extra={"fields": {
            "ingestion_id": ingestion_id, "status": status, "source_id": source_id, "lease_epoch": self.epoch,
        }})

    def interrupted_ingestions(self):
        with self.db.read() as session:
            return rows(session, "SELECT * FROM source_ingestions WHERE status = 'RUNNING'")

    def finalize_ingestion(self, ingestion_id, source_values, is_new_source):
        with self.fenced_ingestion(ingestion_id, reject_cancel=False) as session:
            current = get_ingestion(session, ingestion_id)
            if is_new_source:
                winner, inserted = insert_or_reuse_source_row(session, source_values)
            else:
                winner = row(session, "SELECT * FROM sources WHERE sha256=:sha256", sha256=source_values["sha256"])
                if winner is None:
                    raise RuntimeError("Dedup target source disappeared before finalization.")
                winner = dict(winner)
                inserted = False
            self._transition(
                session, "source_ingestions", current, "SUCCEEDED", INGESTION_TRANSITIONS,
                dict(source_id=winner["id"], finished_at=utc_stamp()),
            )
        LOG.info("ingestion_state_changed", extra={"fields": {
            "ingestion_id": ingestion_id, "status": "SUCCEEDED", "source_id": winner["id"], "lease_epoch": self.epoch,
        }})
        return winner, inserted

    def reconcile_ingestion_from_receipt(self, ingestion_id, source_values, published_new_file):
        with self.fenced() as session:
            current = get_ingestion(session, ingestion_id)
            if current["status"] != "RUNNING":
                return None, False
            if published_new_file:
                winner, inserted = insert_or_reuse_source_row(session, source_values)
            else:
                found = row(session, "SELECT * FROM sources WHERE sha256=:sha256", sha256=source_values["sha256"])
                if found is None or found["stored_path"] != source_values["stored_path"]:
                    raise ValueError("dedup_source_missing_or_mismatched")
                winner, inserted = dict(found), False
            self._transition(
                session, "source_ingestions", current, "SUCCEEDED", INGESTION_TRANSITIONS,
                dict(source_id=winner["id"], finished_at=utc_stamp()),
            )
        LOG.info("ingestion_reconciled_succeeded", extra={"fields": {
            "ingestion_id": ingestion_id, "source_id": winner["id"], "lease_epoch": self.epoch,
        }})
        return winner, inserted

    def reconcile_ingestion(self, ingestion_id):
        error = ("INTERRUPTED", "Previous Runner stopped before completing YouTube ingestion.")
        with self.fenced() as session:
            current = get_ingestion(session, ingestion_id)
            self._transition(
                session, "source_ingestions", current, "INTERRUPTED", INGESTION_TRANSITIONS,
                dict(finished_at=utc_stamp(), error_code=error[0], error_message=error[1]),
            )
