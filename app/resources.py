import ctypes
import json
import os
from pathlib import Path
import shutil
import sys

from .diagnostics import IntakeError


def available_memory_bytes():
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load_percent", ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in (
                    "total_physical", "available_physical", "total_pagefile", "available_pagefile",
                    "total_virtual", "available_virtual", "extended_virtual",
                )
            ]

        state = MemoryStatus()
        state.length = ctypes.sizeof(state)
        read_status = ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx
        read_status.argtypes = (ctypes.POINTER(MemoryStatus),)
        read_status.restype = ctypes.c_int
        if not read_status(ctypes.byref(state)):
            raise ctypes.WinError(ctypes.get_last_error())
        return state.available_physical

    if sys.platform == "linux":
        with Path("/proc/meminfo").open(encoding="ascii") as info:
            for line in info:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    if sys.platform == "darwin":
        try:
            import psutil

            return psutil.virtual_memory().available
        except (ImportError, OSError) as exc:
            raise OSError("Available physical memory could not be measured on macOS.") from exc
    raise OSError("Available physical memory could not be measured on this host.")


def system_free_bytes():
    system_drive = Path(os.environ.get("SystemRoot", r"C:\Windows")).anchor if os.name == "nt" else "/"
    return shutil.disk_usage(system_drive).free


def engine_preflight(storage, logs):
    settings = storage.settings.storage
    minimum = {
        "system_free_bytes": settings.minimum_system_free_bytes,
        "data_free_bytes": storage.reserve,
        "available_memory_bytes": settings.minimum_available_memory_bytes,
    }
    observed = {}
    try:
        observed["system_free_bytes"] = system_free_bytes()
        observed["data_free_bytes"] = shutil.disk_usage(storage.tmp).free
        observed["available_memory_bytes"] = available_memory_bytes()
    except OSError:
        # Missing measurements must prevent a heavyweight launch.
        pass
    unmet = [name for name, limit in minimum.items() if name not in observed or observed[name] < limit]
    (logs / "resource-preflight.json").write_text(json.dumps({
        "observed": observed, "minimum": minimum, "unmet": unmet,
    }, indent=2) + "\n", encoding="utf-8")
    if unmet:
        measurements = ", ".join(f"{name}={observed.get(name, 'unavailable')} (minimum {minimum[name]})" for name in unmet)
        raise IntakeError("RESOURCE_PREFLIGHT_FAILED", f"Engine resource preflight failed: {measurements}.", 503)
