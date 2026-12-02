from collections import Counter
import json
import logging
import os
import signal
import subprocess
from threading import Event, Thread
import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .clips import normalize_and_publish, phase_b_directory, read_publication_receipt, verify_publication
from .database import Database
from .diagnostics import IntakeError, configure_logging
from .fixture import produce_fixture
from .intake import Storage, local_absolute, verify_ffprobe
from .processes import CleanupUnconfirmed, ProcessCancelled, ProcessTimedOut, RunnerLockBusy, prior_process_alive, runner_lock, run_owned
from .queue import CancellationRequested, LeaseUnavailable, Queue, StaleLease
from .settings import load_settings

LOG = logging.getLogger("clippings.runner")


class Runner:
    def __init__(self, db, storage, stop=None):
        self.storage = storage
        self.settings = storage.settings.runtime
        self.queue = Queue(db, self.settings.runner_lease_seconds)
        self.stop = stop if stop is not None else Event()
        self.lease_lost = Event()
        self.retire = Event()
        self.jobs_root = None

    def heartbeat(self):
        while not self.retire.wait(self.settings.runner_heartbeat_seconds):
            try:
                self.queue.renew()
            except (SQLAlchemyError, StaleLease):
                LOG.error("runner_lease_renewal_failed", extra={"fields": {"lease_epoch": self.queue.epoch}})
                self.lease_lost.set()
                return

    def watch(self, claim, token, finished):
        while not finished.is_set():
            if self.stop.is_set() or self.lease_lost.is_set():
                token.set()
                return
            try:
                if self.queue.cancel_pending(claim.job["id"]):
                    token.set()
                    return
            except SQLAlchemyError:
                LOG.error("runner_cancellation_monitor_failed")
                self.stop.set()
                token.set()
                return
            finished.wait(self.settings.cancellation_poll_seconds)

    def guard(self, claim):
        if self.stop.is_set() or self.lease_lost.is_set():
            raise ProcessCancelled
        with self.queue.fenced(claim.job["id"], reject_cancel=True):
            pass

    def evidence_paths(self, claim):
        base = phase_b_directory(self.storage.root, "jobs", claim.job["id"])
        (base / "request.json").write_text(claim.job["request_snapshot_json"] + "\n", encoding="utf-8")
        execution = phase_b_directory(base, "executions", claim.execution["id"])
        (execution / "config.snapshot.json").write_text(
            claim.execution["immutable_config_snapshot_json"] + "\n", encoding="utf-8",
        )
        raw = phase_b_directory(execution, "raw")
        scratch = phase_b_directory(execution, "scratch")
        logs = phase_b_directory(execution, "logs")
        self.queue.paths(claim, raw.relative_to(self.storage.root).as_posix(),
                         logs.relative_to(self.storage.root).as_posix())
        return raw, scratch, logs

    def execute(self, claim):
        started = time.monotonic()
        token, finished = Event(), Event()
        watcher = Thread(target=self.watch, args=(claim, token, finished), name="cancel-watcher")
        watcher.start()
        try:
            self.guard(claim)
            self.storage.preflight()
            if claim.execution["engine_key"] != "fixture" or not self.settings.fixture_enabled:
                raise IntakeError("UNAVAILABLE", "The fixture is disabled on this Runner.", 422)
            snapshot = json.loads(claim.execution["immutable_config_snapshot_json"])
            raw, scratch, logs = self.evidence_paths(claim)

            def run(command, label, timeout):
                return run_owned(command, logs, label, timeout, token,
                                 self.settings.cancellation_grace_seconds, lambda: self.guard(claim))

            self.queue.transition(claim, "RUNNING", "RUNNING", reject_cancel=True)
            code, artifact = produce_fixture(claim.source, raw, self.storage, snapshot, run, token)
            self.queue.exit_code(claim, code)
            self.queue.transition(claim, execution_status="COLLECTING", reject_cancel=True)
            if not artifact.path.is_file():
                failure = "ENGINE_CRASH" if code else "ZERO_OUTPUT"
                raise IntakeError(failure, "The fixture did not produce a candidate.", 422)
            self.queue.transition(claim, execution_status="VALIDATING", reject_cancel=True)
            clip = normalize_and_publish(
                artifact, claim, self.storage, raw, scratch, snapshot, run, token, lambda: self.guard(claim),
            )
            self.queue.record_clip(claim, clip)
            outcome = "PARTIAL_SUCCESS" if code else "SUCCEEDED"
            error = ("ENGINE_CRASH", "The fixture produced a valid clip but exited unsuccessfully.") if code else None
            self.queue.transition(claim, outcome, outcome, error=error,
                                  elapsed=time.monotonic() - started, reject_cancel=True)
        except (CancellationRequested, ProcessCancelled, CleanupUnconfirmed) as exc:
            if self.lease_lost.is_set():
                raise StaleLease("The Runner lost its lease while processing.") from exc
            elapsed = time.monotonic() - started
            if isinstance(exc, CleanupUnconfirmed):
                self.queue.transition(claim, "CANCELLING", "CANCELLING")
                self.queue.transition(claim, "CANCEL_UNCONFIRMED", "CANCEL_UNCONFIRMED",
                                      error=("CANCEL_UNCONFIRMED", str(exc)), elapsed=elapsed)
                self.stop.set()
            elif self.queue.cancel_pending(claim.job["id"]):
                self.queue.transition(claim, "CANCELLING", "CANCELLING")
                self.queue.transition(claim, "CANCELLED", "CANCELLED",
                                      error=("CANCELLED", "Cancellation reconciled."), elapsed=elapsed)
            else:
                self.queue.transition(claim, "INTERRUPTED", "INTERRUPTED",
                                      error=("INTERRUPTED", "Runner stopped."), elapsed=elapsed)
        except (IntakeError, ProcessTimedOut, OSError) as exc:
            if isinstance(exc, OSError):
                LOG.error("runner_execution_system_error", extra={"fields": {
                    "job_id": claim.job["id"], "execution_id": claim.execution["id"],
                    "errno": exc.errno, "winerror": getattr(exc, "winerror", None),
                }})
            if self.queue.cancel_pending(claim.job["id"]):
                self.queue.transition(claim, "CANCELLING", "CANCELLING")
                self.queue.transition(claim, "CANCELLED", "CANCELLED",
                                      error=("CANCELLED", "Cancellation reconciled."),
                                      elapsed=time.monotonic() - started)
            else:
                error = (exc.code, str(exc)) if isinstance(exc, IntakeError) else (
                    ("TIMEOUT", "The controlled fixture exceeded its deadline.") if isinstance(exc, ProcessTimedOut)
                    else ("INVALID_OUTPUT", "The Runner could not access or publish an artifact."))
                execution_status = "TIMED_OUT" if error[0] in {"TIMEOUT", "MEDIA_VALIDATION_TIMEOUT"} else "FAILED"
                status = "PARTIAL_SUCCESS" if self.queue.has_clips(claim.job["id"]) else "FAILED"
                self.queue.transition(claim, status, execution_status, error=error, elapsed=time.monotonic() - started)
        finally:
            finished.set()
            watcher.join()

    def recover(self):
        deadline = time.monotonic() + self.settings.resume_reconciliation_grace_seconds
        journals = sorted(self.jobs_root.glob("*/executions/*/logs/processes.jsonl"))
        for path in journals:
            if not path.is_file() or path.resolve() != path:
                raise RuntimeError("Runner process evidence is unavailable for reconciliation.")
            pending = {}
            log = path.read_text(encoding="utf-8")
            lines = log.splitlines(keepends=True)
            for index, line in enumerate(lines):
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    if index + 1 != len(lines) or line.endswith("\n"):
                        raise
                    LOG.warning("runner_retained_partial_process_receipt")
                    continue
                key = item["stage"], item["pid"]
                if item["event"] == "started":
                    pending[key] = item
                else:
                    pending.pop(key, None)
            for item in pending.values():
                while prior_process_alive(item["actual_pid"], item["creation"]):
                    if self.stop.wait(0.1) or self.lease_lost.is_set() or time.monotonic() >= deadline:
                        raise RuntimeError("An old owned process still requires reconciliation.")
                LOG.info("runner_prior_process_confirmed_gone", extra={"fields": {"pid": item["actual_pid"]}})
        for job in self.queue.interrupted():
            self.queue.reconcile(job["id"])
            LOG.warning("runner_job_reconciled_interrupted", extra={"fields": {"job_id": job["id"]}})

        clips = phase_b_directory(self.storage.root, "clips")
        self.recover_publications(clips)
        for path in self.jobs_root.glob("*/executions/*/scratch/*.part"):
            LOG.warning("staged_clip_retained", extra={"fields": {"artifact": path.relative_to(self.storage.root).as_posix()}})

    def recover_publications(self, clips):
        root = self.storage.root
        with self.queue.db.read() as session:
            known = {item["file_path"]: dict(item) for item in session.execute(text("SELECT * FROM clips")).mappings()}
        receipts = []
        for path in sorted(self.jobs_root.glob("*/executions/*/scratch/*.publication.json")):
            if self.stop.is_set():
                return
            fields = {"receipt": path.relative_to(root).as_posix()}
            try:
                values, final = read_publication_receipt(root, path)
            except (ValueError, OSError, RuntimeError) as exc:
                LOG.warning("clip_publication_receipt_retained", extra={"fields": {
                    **fields, "reason": "unreadable_or_invalid_receipt", "error_type": type(exc).__name__,
                }})
                continue
            receipts.append((fields, values, final))

        receipt_counts = Counter(values["id"] for _, values, _ in receipts)
        for fields, values, final in receipts:
            if self.stop.is_set():
                return
            if receipt_counts[values["id"]] > 1:
                LOG.warning("clip_publication_receipt_retained", extra={"fields": {
                    **fields, "reason": "ambiguous_clip_id_across_receipts",
                }})
                continue
            if known.get(values["file_path"]) == values:
                continue
            try:
                if not verify_publication(root, final, values, self.stop):
                    raise ValueError("final_size_or_hash_mismatch")
                if self.queue.recover_clip(values):
                    LOG.info("clip_publication_recovered", extra={"fields": {**fields, "clip_id": values["id"]}})
                known[values["file_path"]] = values
            except ProcessCancelled:
                return
            except (ValueError, IntakeError, OSError) as exc:
                reason = str(exc) if type(exc) is ValueError else "final_file_unavailable_or_unconfined"
                LOG.warning("clip_publication_receipt_retained", extra={"fields": {
                    **fields, "reason": reason, "error_type": type(exc).__name__,
                }})

        observed = {path.relative_to(root).as_posix() for path in clips.iterdir() if path.is_file()}
        for item in sorted(observed ^ known.keys()):
            LOG.warning("clip_artifact_needs_reconciliation", extra={"fields": {"artifact": item}})

    def run(self):
        self.jobs_root = phase_b_directory(self.storage.root, "jobs")
        with runner_lock(self.jobs_root / ".runner.lock"):
            epoch = self.queue.acquire()
            heartbeat = Thread(target=self.heartbeat, name="lease-heartbeat")
            heartbeat.start()
            LOG.info("runner_started", extra={"fields": {"lease_epoch": epoch, "process_id": os.getpid()}})
            try:
                self.recover()
                while not self.stop.is_set() and not self.lease_lost.is_set():
                    claim = self.queue.claim()
                    if claim is not None:
                        LOG.info("runner_job_claimed", extra={"fields": {
                            "job_id": claim.job["id"], "execution_id": claim.execution["id"], "lease_epoch": epoch,
                        }})
                        self.execute(claim)
                    else:
                        self.stop.wait(self.settings.poll_seconds)
                if self.lease_lost.is_set():
                    raise StaleLease("Runner stopped because lease renewal failed.")
            finally:
                self.retire.set()
                heartbeat.join()
                self.queue.release()
                LOG.info("runner_stopped", extra={"fields": {"lease_epoch": epoch}})


def verify_ffmpeg(executable):
    message = "FFmpeg is unavailable. Set CLIPPINGS_FFMPEG_PATH to a usable local FFmpeg executable."
    if not local_absolute(executable) or not executable.is_file():
        raise RuntimeError(message)
    try:
        result = subprocess.run([str(executable), "-version"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(message) from exc
    if result.returncode or not result.stdout.startswith(b"ffmpeg version "):
        raise RuntimeError(message)


def main():
    from .operations import stop_monitor

    settings = load_settings()
    configure_logging(settings.app.log_level)
    stop = Event()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    monitor, monitor_done = stop_monitor(stop.set)
    db = None
    try:
        verify_ffprobe(settings.media.ffprobe_path)
        verify_ffmpeg(settings.media.ffmpeg_path)
        storage = Storage(settings)
        db = Database(storage.root / "app.db")
        db.migrate()
        Runner(db, storage, stop).run()
    except (LeaseUnavailable, RunnerLockBusy, StaleLease, RuntimeError, OSError, SQLAlchemyError):
        LOG.exception("runner_stopped_with_diagnostic")
        return 1
    finally:
        if db is not None:
            db.close()
        monitor_done.set()
        if monitor is not None:
            monitor.join()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
