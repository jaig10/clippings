from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from .jobs import utc_stamp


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


def process_evidence(path, **fields):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"timestamp": utc_stamp(), **fields}, ensure_ascii=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def run_owned(command, logs, label, timeout, cancelled, grace, assert_owner):
    if os.name == "nt":
        from .windows_process import WindowsJob
        containment = WindowsJob()
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW}
    else:
        containment = PosixGroup()
        flags = {"start_new_session": True}
    evidence = logs / "processes.jsonl"
    stdout = logs / f"{label}.stdout.log"
    stderr = logs / f"{label}.stderr.log"
    bootstrap = str(Path(__file__).with_name("process_child.py"))
    ready = logs / f"{label}.ready"
    assert_owner()
    if cancelled.is_set():
        raise ProcessCancelled
    with containment, stdout.open("xb") as output, stderr.open("xb") as errors:
        interpreter = getattr(sys, "_base_executable", sys.executable)
        process = subprocess.Popen([interpreter, bootstrap, str(ready), *map(str, command)], stdin=subprocess.PIPE,
                                   stdout=output, stderr=errors, cwd=logs.parent, close_fds=True, **flags)
        assigned = False
        actual_pid = process.pid
        try:
            creation = containment.assign(process.pid)
            assigned = True
            deadline = time.monotonic() + 5
            while not ready.is_file():
                if cancelled.wait(0.05):
                    raise ProcessCancelled
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise OSError("The owned process bootstrap did not become ready.")
            actual_pid = int(ready.read_text(encoding="ascii"))
            if actual_pid != process.pid:
                if os.name != "nt":
                    raise OSError("Unexpected process bootstrap identity.")
                creation = containment.assign(actual_pid)
            arguments = [arg.split("=", 1)[0] if arg.startswith("-") else "<arg>"
                         for arg in map(str, command[1:])]
            process_evidence(evidence, event="started", stage=label, pid=process.pid,
                             actual_pid=actual_pid, creation=creation, executable=Path(command[0]).name,
                             arguments=arguments, working_directory="execution", ownership="runner_owned")
            assert_owner()
            if cancelled.is_set():
                raise ProcessCancelled
            process.stdin.write(b"1")
            process.stdin.close()
            start = time.monotonic()
            while process.poll() is None:
                if cancelled.wait(0.05):
                    raise ProcessCancelled
                if time.monotonic() - start >= timeout:
                    raise ProcessTimedOut
            return process.returncode, stdout
        finally:
            process.stdin.close()
            try:
                # On POSIX reap the group leader after signalling, before checking the group.
                if os.name != "nt" and assigned and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=grace)
                total = containment.cleanup(grace) if assigned else None
                process.wait(timeout=grace)
                process_evidence(evidence, event="cleaned", stage=label, pid=process.pid,
                                 exit_code=process.returncode, active_processes=0, total_processes=total)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                raise CleanupUnconfirmed("Owned subprocess cleanup could not be confirmed.") from exc
