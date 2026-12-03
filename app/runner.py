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

from .clips import (
    assert_not_cancelled,
    normalize_and_publish,
    phase_b_directory,
    read_publication_receipt,
    verify_publication,
)
from .clips_kitty import produce_clips_kitty
from .database import Database
from .diagnostics import IntakeError, configure_logging
from .fixture import produce_fixture
from .intake import (
    CHUNK_BYTES,
    Storage,
    cleanup_unused_source_files,
    local_absolute,
    parse_probe,
    prepare_source_publication,
    probe_command,
    publish_source_files,
    stage_source,
    verify_ffprobe,
)
from .openshorts import produce_openshorts
from .processes import CleanupUnconfirmed, ProcessCancelled, ProcessTimedOut, RunnerLockBusy, prior_process_alive, runner_lock, run_owned
from .queue import CancellationRequested, LeaseUnavailable, Queue, StaleLease
from .settings import load_settings
from .youtube import (
    build_yt_dlp_command,
    cleanup_ingestion_temp,
    locate_downloaded_media,
    read_ingestion_publication_receipt,
    sanitize_yt_dlp_error,
    verify_yt_dlp,
    write_ingestion_publication_receipt,
)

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
        self.ingestions_root = None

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
            engine_key = claim.execution["engine_key"]
            if engine_key == "fixture":
                if not self.settings.fixture_enabled:
                    raise IntakeError("UNAVAILABLE", "The fixture is disabled on this Runner.", 422)
            elif engine_key == "clips_kitty":
                if not self.storage.settings.engines.clips_kitty.enabled:
                    raise IntakeError("UNAVAILABLE", "Clips Kitty is disabled on this Runner.", 422)
            elif engine_key == "openshorts":
                if not self.storage.settings.engines.openshorts.enabled:
                    raise IntakeError("UNAVAILABLE", "OpenShorts is disabled on this Runner.", 422)
            else:
                raise IntakeError("UNAVAILABLE", f"Engine {engine_key!r} is unsupported on this Runner.", 422)

            snapshot = json.loads(claim.execution["immutable_config_snapshot_json"])
            raw, scratch, logs = self.evidence_paths(claim)
            stage_counts = Counter()

            def run(command, label, timeout):
                stage_counts[label] += 1
                unique_label = label if stage_counts[label] == 1 else f"{label}_{stage_counts[label]}"
                return run_owned(command, logs, unique_label, timeout, token,
                                 self.settings.cancellation_grace_seconds, lambda: self.guard(claim))

            if engine_key == "fixture":
                self.queue.transition(claim, "RUNNING", "RUNNING", reject_cancel=True)
                code, artifact = produce_fixture(claim.source, raw, self.storage, snapshot, run, token)
                artifacts = [artifact] if artifact.path.is_file() else []
            elif engine_key == "clips_kitty":
                self.queue.transition(claim, "RUNNING", "RUNNING", reject_cancel=True)
                code, artifacts = produce_clips_kitty(
                    claim.source, raw, logs, self.storage, snapshot, token,
                    self.settings.cancellation_grace_seconds, lambda: self.guard(claim),
                )
            else:
                code, artifacts = produce_openshorts(
                    claim.source, raw, logs, scratch, self.storage, snapshot, token,
                    self.settings.cancellation_grace_seconds, lambda: self.guard(claim),
                    lambda: self.queue.transition(claim, "RUNNING", "RUNNING", reject_cancel=True),
                    lambda source, digest: self.queue.transcript(claim, source, digest),
                )

            self.queue.exit_code(claim, code)
            engine_timeout = engine_key == "openshorts" and code == 124
            if engine_timeout and not artifacts:
                raise IntakeError("ENGINE_TIMEOUT", "OpenShorts exceeded its qualified wall deadline.", 422)
            self.queue.transition(claim, execution_status="COLLECTING", reject_cancel=True)
            if not artifacts:
                failure = "ENGINE_CRASH" if code else "ZERO_OUTPUT"
                raise IntakeError(failure, f"{engine_key} did not produce a candidate.", 422)
            self.queue.transition(claim, execution_status="VALIDATING", reject_cancel=True)

            published = 0
            first_error = None
            for artifact in artifacts:
                try:
                    clip = normalize_and_publish(
                        artifact, claim, self.storage, raw, scratch, snapshot, run, token, lambda: self.guard(claim),
                    )
                except IntakeError as exc:
                    if first_error is None:
                        first_error = exc
                    continue
                self.queue.record_clip(claim, clip)
                published += 1

            if published == 0:
                raise first_error or IntakeError("INVALID_OUTPUT", "No candidate clip passed validation.", 422)
            if first_error is not None:
                outcome = "PARTIAL_SUCCESS"
                error = (first_error.code, str(first_error))
            elif engine_timeout:
                outcome = "PARTIAL_SUCCESS"
                error = ("ENGINE_TIMEOUT", "OpenShorts reached its deadline after producing a valid clip.")
            elif code:
                outcome = "PARTIAL_SUCCESS"
                error = ("ENGINE_CRASH", f"{engine_key} produced a valid clip but exited unsuccessfully.")
            else:
                outcome = "SUCCEEDED"
                error = None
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
                execution_status = (
                    "UNAVAILABLE" if error[0] == "UNAVAILABLE"
                    else "TIMED_OUT" if error[0] in {"TIMEOUT", "ENGINE_TIMEOUT", "MEDIA_VALIDATION_TIMEOUT"}
                    else "FAILED"
                )
                status = "PARTIAL_SUCCESS" if self.queue.has_clips(claim.job["id"]) else "FAILED"
                self.queue.transition(claim, status, execution_status, error=error, elapsed=time.monotonic() - started)
        finally:
            finished.set()
            watcher.join()

    def _reconcile_process_journals(self, journals, deadline):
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

    def recover(self):
        deadline = time.monotonic() + self.settings.resume_reconciliation_grace_seconds
        journals = sorted(self.jobs_root.glob("*/executions/*/logs/processes.jsonl"))
        journals.extend(sorted(self.ingestions_root.glob("*/logs/processes.jsonl")))
        self._reconcile_process_journals(journals, deadline)
        for job in self.queue.interrupted():
            self.queue.reconcile(job["id"])
            LOG.warning("runner_job_reconciled_interrupted", extra={"fields": {"job_id": job["id"]}})
        for ingestion in self.queue.interrupted_ingestions():
            self._recover_interrupted_ingestion(ingestion)
            cleanup_ingestion_temp(self.ingestions_root / ingestion["id"] / "tmp")

        clips = phase_b_directory(self.storage.root, "clips")
        self.recover_publications(clips)
        for path in self.jobs_root.glob("*/executions/*/scratch/*.part"):
            LOG.warning("staged_clip_retained", extra={"fields": {"artifact": path.relative_to(self.storage.root).as_posix()}})

    def _recover_interrupted_ingestion(self, ingestion):
        ingestion_id = ingestion["id"]
        receipt_path = self.ingestions_root / ingestion_id / "publication.json"
        if receipt_path.exists():
            try:
                source_values, final_path, published_new_file = read_ingestion_publication_receipt(
                    self.storage.root, receipt_path, ingestion,
                )
                winner, inserted = self.queue.reconcile_ingestion_from_receipt(
                    ingestion_id, source_values, published_new_file,
                )
                if published_new_file and winner is not None and winner["id"] != source_values["id"]:
                    sidecar = final_path.with_name("source.json")
                    cleanup_unused_source_files(self.storage, final_path, sidecar)
                return
            except (ValueError, OSError, RuntimeError) as exc:
                LOG.warning("ingestion_publication_receipt_retained", extra={"fields": {
                    "ingestion_id": ingestion_id,
                    "receipt": receipt_path.relative_to(self.storage.root).as_posix(),
                    "reason": str(exc) if type(exc) is ValueError else type(exc).__name__,
                }})
        self.queue.reconcile_ingestion(ingestion_id)
        LOG.warning("runner_ingestion_reconciled_interrupted", extra={"fields": {"ingestion_id": ingestion_id}})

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

    def watch_ingestion(self, ingestion_id, token, finished):
        while not finished.is_set():
            if self.stop.is_set() or self.lease_lost.is_set():
                token.set()
                return
            try:
                if self.queue.ingestion_cancel_pending(ingestion_id):
                    token.set()
                    return
            except SQLAlchemyError:
                LOG.error("runner_ingestion_cancellation_monitor_failed")
                self.stop.set()
                token.set()
                return
            finished.wait(self.settings.cancellation_poll_seconds)

    def guard_ingestion(self, ingestion_id):
        if self.stop.is_set() or self.lease_lost.is_set():
            raise ProcessCancelled
        with self.queue.fenced_ingestion(ingestion_id, reject_cancel=True):
            pass

    def execute_ingestion(self, ingestion):
        ingestion_id = ingestion["id"]
        token, finished = Event(), Event()
        watcher = Thread(target=self.watch_ingestion, args=(ingestion_id, token, finished), name="ingest-cancel-watcher")
        watcher.start()
        download_dir = None
        try:
            self.guard_ingestion(ingestion_id)
            self.storage.preflight()
            media = self.storage.settings.media
            if media.yt_dlp_path is None or not local_absolute(media.yt_dlp_path) or not media.yt_dlp_path.is_file():
                raise IntakeError("MEDIA_TOOL_UNAVAILABLE", "yt-dlp is not configured on this Runner.", 503)

            base = phase_b_directory(self.ingestions_root, ingestion_id)
            logs = phase_b_directory(base, "logs")
            download_dir = phase_b_directory(base, "tmp")
            self.queue.ingestion_paths(
                ingestion_id,
                download_dir.relative_to(self.storage.root).as_posix(),
                logs.relative_to(self.storage.root).as_posix(),
            )

            def run(command, label, timeout):
                return run_owned(
                    command, logs, label, timeout, token,
                    self.settings.cancellation_grace_seconds, lambda: self.guard_ingestion(ingestion_id),
                )

            max_bytes = self.storage.settings.uploads.max_upload_bytes
            command = build_yt_dlp_command(
                media.yt_dlp_path,
                media.ffmpeg_path.parent,
                ingestion["source_url"],
                download_dir,
                max_bytes,
                media.yt_dlp_socket_timeout_seconds,
            )
            code, _ = run(command, "yt_dlp", media.yt_dlp_timeout_seconds)
            if code != 0:
                err_code, err_msg = sanitize_yt_dlp_error(logs / "yt_dlp.stderr.log", code)
                raise IntakeError(err_code, err_msg, 422)

            downloaded, extension = locate_downloaded_media(download_dir, media.allowed_extensions, max_bytes)
            with stage_source(self.storage, downloaded.name, downloaded.stat().st_size) as stage:
                with downloaded.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
                        assert_not_cancelled(token)
                        stage.append(chunk)
                stage.finish()
                probe_exit, probe_log = run(
                    probe_command(media.ffprobe_path, stage.path, extension),
                    "ffprobe",
                    media.probe_timeout_seconds,
                )
                if probe_exit != 0:
                    raise IntakeError("INVALID_MEDIA", "FFprobe could not validate a video stream and duration.", 422)
                metadata = parse_probe(probe_log.read_bytes())
                self.guard_ingestion(ingestion_id)
                source_values, needs_publish, final = prepare_source_publication(
                    self.queue.db, stage, ingestion["category"], "youtube_download", ingestion["source_url"], metadata=metadata,
                )
                write_ingestion_publication_receipt(base / "publication.json", ingestion, source_values, needs_publish)
                sidecar = None
                if needs_publish:
                    sidecar = publish_source_files(self.storage, stage, source_values, final)
                winner, inserted = self.queue.finalize_ingestion(ingestion_id, source_values, needs_publish)
                if needs_publish and winner["id"] != source_values["id"] and sidecar is not None:
                    cleanup_unused_source_files(self.storage, final, sidecar)
        except (CancellationRequested, ProcessCancelled, CleanupUnconfirmed) as exc:
            if self.lease_lost.is_set():
                raise StaleLease("The Runner lost its lease during YouTube ingestion.") from exc
            if isinstance(exc, CleanupUnconfirmed):
                self.queue.complete_ingestion(ingestion_id, "INTERRUPTED", error=("CANCEL_UNCONFIRMED", str(exc)))
                self.stop.set()
            elif self.queue.ingestion_cancel_pending(ingestion_id):
                self.queue.complete_ingestion(
                    ingestion_id, "CANCELLED", error=("CANCELLED", "YouTube ingestion cancelled."),
                )
            else:
                self.queue.complete_ingestion(
                    ingestion_id, "INTERRUPTED", error=("INTERRUPTED", "Runner stopped."),
                )
        except (IntakeError, ProcessTimedOut, OSError) as exc:
            if isinstance(exc, OSError):
                LOG.error("runner_ingestion_system_error", extra={"fields": {
                    "ingestion_id": ingestion_id, "errno": exc.errno, "winerror": getattr(exc, "winerror", None),
                }})
            if self.queue.ingestion_cancel_pending(ingestion_id):
                self.queue.complete_ingestion(
                    ingestion_id, "CANCELLED", error=("CANCELLED", "YouTube ingestion cancelled."),
                )
            else:
                error = (exc.code, str(exc)) if isinstance(exc, IntakeError) else (
                    ("TIMEOUT", "YouTube ingestion exceeded its deadline.") if isinstance(exc, ProcessTimedOut)
                    else ("STORAGE_ERROR", "YouTube ingestion encountered a filesystem error.")
                )
                self.queue.complete_ingestion(ingestion_id, "FAILED", error=error)
        finally:
            finished.set()
            watcher.join()
            if download_dir is not None:
                cleanup_ingestion_temp(download_dir)

    def run(self):
        self.jobs_root = phase_b_directory(self.storage.root, "jobs")
        self.ingestions_root = phase_b_directory(self.storage.root, "ingestions")
        with runner_lock(self.jobs_root / ".runner.lock"):
            epoch = self.queue.acquire()
            heartbeat = Thread(target=self.heartbeat, name="lease-heartbeat")
            heartbeat.start()
            LOG.info("runner_started", extra={"fields": {"lease_epoch": epoch, "process_id": os.getpid()}})
            try:
                self.recover()
                while not self.stop.is_set() and not self.lease_lost.is_set():
                    kind, item = self.queue.claim_next()
                    if kind == "job":
                        LOG.info("runner_job_claimed", extra={"fields": {
                            "job_id": item.job["id"], "execution_id": item.execution["id"], "lease_epoch": epoch,
                        }})
                        self.execute(item)
                    elif kind == "ingestion":
                        LOG.info("runner_ingestion_claimed", extra={"fields": {
                            "ingestion_id": item["id"], "video_id": item["youtube_video_id"], "lease_epoch": epoch,
                        }})
                        self.execute_ingestion(item)
                    elif kind == "ingestion_cancelled":
                        LOG.info("runner_ingestion_cancelled_before_start", extra={"fields": {
                            "ingestion_id": item["id"], "lease_epoch": epoch,
                        }})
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
        if settings.media.yt_dlp_path is not None:
            verify_yt_dlp(settings.media.yt_dlp_path)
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
