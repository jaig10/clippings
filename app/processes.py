from contextlib import contextmanager
import errno
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from .jobs import utc_stamp


LOG = logging.getLogger("clippings.processes")


class ProcessCancelled(RuntimeError):
    pass


class ProcessTimedOut(RuntimeError):
    pass


class CleanupUnconfirmed(RuntimeError):
    pass


class RunnerLockBusy(RuntimeError):
    pass


@contextmanager
def runner_lock(path: Path):
    """Guard live local ownership separately from SQLite's expiring write authority."""
    with path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            def acquire():
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)

            def release():
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            def acquire():
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release():
                fcntl.flock(lock, fcntl.LOCK_UN)

        try:
            acquire()
        except OSError as exc:
            raise RunnerLockBusy("A live Runner still owns this data directory.") from exc
        try:
            yield
        finally:
            release()


class PosixGroup:
    def __enter__(self):
        self.pid = None
        return self

    def assign(self, pid):
        self.pid = pid
        return None

    def cleanup(self, grace):
        if not prior_process_alive(self.pid, None):
            return None
        os.killpg(self.pid, signal.SIGKILL)
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if not prior_process_alive(self.pid, None):
                return None
            time.sleep(0.05)
        raise RuntimeError("The process group did not empty after termination.")

    def __exit__(self, *_exc):
        return False


def prior_process_alive(pid, creation):
    if os.name == "nt":
        from .windows_process import wrapper_alive
        return wrapper_alive(pid, creation)
    try:
        os.killpg(pid, 0)
        return True
    except ProcessLookupError:
        return False


def transient_windows_file_error(exc):
    if os.name != "nt":
        return False
    winerror = getattr(exc, "winerror", None)
    return winerror in {5, 32, 33} or (winerror is None and exc.errno in {errno.EACCES, errno.EPERM})


def open_evidence(path):
    deadline = time.monotonic() + 1
    while True:
        try:
            return path.open("a", encoding="utf-8")
        except OSError as exc:
            if not transient_windows_file_error(exc) or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def process_evidence(path, **fields):
    # Retry opening only. A write or fsync failure may already have appended part of the receipt.
    with open_evidence(path) as handle:
        handle.write(json.dumps({"timestamp": utc_stamp(), **fields}, ensure_ascii=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def bootstrap_pid(ready, process, cancelled):
    deadline = time.monotonic() + 5
    while True:
        try:
            value = ready.read_text(encoding="ascii")
        except OSError as exc:
            if not isinstance(exc, FileNotFoundError) and not transient_windows_file_error(exc):
                raise
            if process.poll() is not None or time.monotonic() >= deadline:
                raise OSError(exc.errno, "The owned process bootstrap did not become ready.", None,
                              getattr(exc, "winerror", None)) from exc
        else:
            if not value.isdecimal() or int(value) <= 0:
                raise OSError("The owned process bootstrap returned an invalid identity.")
            return int(value)
        if cancelled.wait(0.05):
            raise ProcessCancelled


def log_process_error(label, action, exc):
    LOG.error("owned_process_system_error", extra={"fields": {
        "stage": label, "action": action, "errno": getattr(exc, "errno", None),
        "winerror": getattr(exc, "winerror", None), "error_type": type(exc).__name__,
    }})


class OwnedProcess:
    """Managed subprocess inside OS job/group containment with processes.jsonl receipts."""

    def __init__(self, command, logs, label, cancelled, grace, assert_owner, env=None, cwd=None):
        self.command = list(command)
        self.logs = logs
        self.label = label
        self.cancelled = cancelled
        self.grace = grace
        self.assert_owner = assert_owner
        self.env = env
        self.cwd = cwd or logs.parent
        self.containment = None
        self.process = None
        self.output = None
        self.errors = None
        self.assigned = False
        self.evidence = logs / "processes.jsonl"
        self.stdout_path = logs / f"{label}.stdout.log"
        self.stderr_path = logs / f"{label}.stderr.log"

    def __enter__(self):
        if os.name == "nt":
            from .windows_process import WindowsJob
            self.containment = WindowsJob()
            flags = {"creationflags": subprocess.CREATE_NO_WINDOW}
        else:
            self.containment = PosixGroup()
            flags = {"start_new_session": True}
        bootstrap = str(Path(__file__).with_name("process_child.py"))
        ready = self.logs / f"{self.label}.ready"
        self.assert_owner()
        if self.cancelled.is_set():
            raise ProcessCancelled
        self.containment.__enter__()
        try:
            self.output = self.stdout_path.open("xb")
            self.errors = self.stderr_path.open("xb")
            interpreter = getattr(sys, "_base_executable", sys.executable)
            self.process = subprocess.Popen(
                [interpreter, bootstrap, str(ready), *map(str, self.command)],
                stdin=subprocess.PIPE,
                stdout=self.output,
                stderr=self.errors,
                cwd=self.cwd,
                env=self.env,
                close_fds=True,
                **flags,
            )
            action = "assign_wrapper"
            try:
                creation = self.containment.assign(self.process.pid)
                self.assigned = True
                action = "read_bootstrap_identity"
                actual_pid = bootstrap_pid(ready, self.process, self.cancelled)
                if actual_pid != self.process.pid:
                    action = "assign_bootstrap"
                    if os.name != "nt":
                        raise OSError("Unexpected process bootstrap identity.")
                    creation = self.containment.assign(actual_pid)
                arguments = [arg.split("=", 1)[0] if arg.startswith("-") else "<arg>"
                             for arg in map(str, self.command[1:])]
                action = "append_start_receipt"
                process_evidence(self.evidence, event="started", stage=self.label, pid=self.process.pid,
                                 actual_pid=actual_pid, creation=creation, executable=Path(self.command[0]).name,
                                 arguments=arguments, working_directory="execution", ownership="runner_owned")
                self.assert_owner()
                if self.cancelled.is_set():
                    raise ProcessCancelled
                action = "open_gate"
                self.process.stdin.write(b"1")
                self.process.stdin.close()
                return self
            except OSError as exc:
                log_process_error(self.label, action, exc)
                raise
        except Exception:
            self.__exit__(None, None, None)
            raise

    def poll(self):
        return self.process.poll() if self.process is not None else None

    @property
    def returncode(self):
        return self.process.returncode if self.process is not None else None

    def __exit__(self, *_exc):
        cleanup_error = None
        if self.process is not None:
            try:
                try:
                    if self.process.stdin is not None:
                        self.process.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
                if os.name != "nt" and self.assigned and self.process.poll() is None:
                    os.killpg(self.process.pid, signal.SIGKILL)
                    self.process.wait(timeout=self.grace)
                total = self.containment.cleanup(self.grace) if self.assigned else None
                self.process.wait(timeout=self.grace)
                process_evidence(self.evidence, event="cleaned", stage=self.label, pid=self.process.pid,
                                 exit_code=self.process.returncode, active_processes=0, total_processes=total)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                log_process_error(self.label, "cleanup", exc)
                cleanup_error = CleanupUnconfirmed("Owned subprocess cleanup could not be confirmed.")
                cleanup_error.__cause__ = exc
        for stream in (self.errors, self.output):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        if self.containment is not None:
            try:
                self.containment.__exit__(None, None, None)
            except OSError:
                pass
        if cleanup_error is not None:
            raise cleanup_error
        return False


def start_owned_process(command, logs, label, cancelled, grace, assert_owner, env=None, cwd=None):
    return OwnedProcess(command, logs, label, cancelled, grace, assert_owner, env=env, cwd=cwd)


def run_owned(command, logs, label, timeout, cancelled, grace, assert_owner, env=None, cwd=None):
    with start_owned_process(command, logs, label, cancelled, grace, assert_owner, env=env, cwd=cwd) as owned:
        start = time.monotonic()
        while owned.poll() is None:
            if cancelled.wait(0.05):
                raise ProcessCancelled
            if time.monotonic() - start >= timeout:
                raise ProcessTimedOut
        return owned.returncode, owned.stdout_path
