"""Start and stop the local API and Runner from the same managed data directory."""

import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import Event, Thread
import time
from uuid import uuid4

from .clips import phase_b_directory
from .intake import Storage
from .processes import RunnerLockBusy, runner_lock
from .settings import load_settings


def stop_monitor(callback):
    done = Event()
    filename = os.environ.get("CLIPPINGS_STOP_FILE")
    if not filename:
        return None, done

    def watch():
        path = Path(filename)
        while not done.wait(0.2):
            if path.is_file():
                callback()
                return

    thread = Thread(target=watch, name="operator-stop")
    thread.start()
    return thread, done


def start(directory, grace):
    current = directory / "current"
    with runner_lock(directory / ".launcher.lock"):
        if current.exists():
            raise RuntimeError("A prior managed launch is unresolved. Request stop and confirm its children exited before recovering the marker.")
        run_id = str(uuid4())
        stop_path = directory / f"{run_id}.stop"
        stop = Event()
        for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: stop.set())

        children = []
        code = 0
        try:
            temp = directory / f"{run_id}.tmp"
            temp.write_text(run_id, encoding="ascii")
            os.replace(temp, current)
            env = {**os.environ, "CLIPPINGS_STOP_FILE": str(stop_path)}
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            for module in ("app", "app.runner"):
                log = directory / f"{run_id}-{module}.log"
                with log.open("xb") as output:
                    child = subprocess.Popen([sys.executable, "-m", module], env=env,
                                             stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                             creationflags=flags)
                children.append(child)
            print(f"Started API and Runner. Managed logs: {directory}", flush=True)
            while not stop.wait(0.2):
                exited = [child.poll() for child in children if child.poll() is not None]
                if exited or stop_path.is_file():
                    code = int(any(exited))
                    break
        finally:
            stop_path.touch(exist_ok=True)
            deadline = time.monotonic() + grace
            for child in children:
                try:
                    child.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    print(f"Shutdown could not be confirmed for owned process PID {child.pid}.", file=sys.stderr)
                    code = 1
            if all(child.poll() is not None for child in children):
                current.unlink(missing_ok=True)
                stop_path.unlink(missing_ok=True)
        return code


def stop(directory, grace):
    current = directory / "current"
    try:
        run_id = current.read_text(encoding="ascii")
    except FileNotFoundError:
        print("No script-managed API or Runner is registered.")
        return 0
    if str(uuid_from_text(run_id)) != run_id:
        raise RuntimeError("Managed process marker is invalid.")
    (directory / f"{run_id}.stop").touch(exist_ok=True)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        try:
            if current.read_text(encoding="ascii") != run_id:
                return 0
        except FileNotFoundError:
            return 0
        time.sleep(0.2)
    print("Managed shutdown was requested but could not be confirmed.", file=sys.stderr)
    return 1


def uuid_from_text(value):
    from uuid import UUID
    return UUID(value)


def main():
    if sys.argv[1:] not in (["start"], ["stop"]):
        raise SystemExit("Use python -m app.operations start|stop.")
    settings = load_settings()
    directory = phase_b_directory(Storage(settings).root, "operations")
    grace = settings.runtime.graceful_shutdown_seconds + settings.runtime.cancellation_grace_seconds
    try:
        return (start if sys.argv[1] == "start" else stop)(directory, grace)
    except (RunnerLockBusy, OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
