"""Windows smoke test for the proposed local evaluator provider. No scoring integration."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, TimeoutError as WaitTimeout
import ctypes
from ctypes import wintypes
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import struct
import subprocess
import sys
from threading import Event
import time
import zlib

import httpx

PINNED = {
    "server": "feea01ec6157fd042eef899ff2ae789fb1a1a0f9dab225145cddabf1b2e7ebba",
    "model": "0cf76814555b8665149075b74ab6b5c1d428ea1d3d01c1918c12012e8d7c9f58",
    "projector": "db9a3a1648cab1ebc3af4a2b0c8145dd8faebf6f7dd7b16e7dc1842229f14ac4",
}
MINIMUM = {"physical_mib": 2816, "commit_headroom_mib": 3584}
MIB = 1024 * 1024
COLORS = {"red": bytes((230, 0, 0)), "blue": bytes((0, 0, 230))}
SCHEMA = {
    "type": "object", "properties": {"color": {"type": "string", "enum": list(COLORS)}},
    "required": ["color"], "additionalProperties": False,
}


class Performance(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
        "commit_total", "commit_limit", "commit_peak", "physical_total", "physical_available",
        "system_cache", "kernel_total", "kernel_paged", "kernel_nonpaged", "page_size",
    )] + [(name, wintypes.DWORD) for name in ("handles", "processes", "threads")]


def capacity():
    performance = Performance()
    get = ctypes.WinDLL("psapi", use_last_error=True).GetPerformanceInfo
    get.argtypes = [ctypes.POINTER(Performance), wintypes.DWORD]
    get.restype = wintypes.BOOL
    if not get(ctypes.byref(performance), ctypes.sizeof(performance)):
        raise ctypes.WinError(ctypes.get_last_error())
    pages = performance.commit_limit - performance.commit_total
    return {
        "physical_mib": performance.physical_available * performance.page_size // MIB,
        "commit_headroom_mib": pages * performance.page_size // MIB,
        "total_physical_mib": performance.physical_total * performance.page_size // MIB,
    }


def check_capacity(evidence, field):
    available = evidence[field] = capacity()
    if any(available[key] < limit for key, limit in MINIMUM.items()):
        evidence["status"] = "RESOURCE_UNAVAILABLE"
        return False
    return True


def image_data(color):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    header = struct.pack(">IIBBBBB", 224, 224, 8, 2, 0, 0, 0)
    pixels = (b"\0" + COLORS[color] * 224) * 224
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def decode_output(body):
    try:
        choice, = body["choices"]
        if choice["finish_reason"] != "stop":
            raise ValueError("incomplete completion")
        data = json.loads(choice["message"]["content"])
        if set(data) != {"color"} or data["color"] not in COLORS:
            raise ValueError("incorrect schema")
        return data["color"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("Invalid structured provider response.") from exc


def validate_negative_responses():
    invalid = (
        {"finish_reason": "stop", "message": {"content": "{''"}},
        {"finish_reason": "length", "message": {"content": '{"color":"red"}'}},
        {"finish_reason": "stop", "message": {"content": '{"color":"yellow"}'}},
    )
    for item in invalid:
        try:
            decode_output({"choices": [item]})
        except ValueError:
            continue
        raise AssertionError("Accepted malformed or truncated output.")


def request_color(client, color, timeout=90):
    response = client.post("/v1/chat/completions", json={
        "model": "evaluator-smoke", "max_tokens": 64, "temperature": 0, "stream": False,
        "response_format": {"type": "json_schema", "json_schema": {"name": "frame_color", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "What is the dominant color of the frame, red or blue?"},
            {"type": "image_url", "image_url": {"url": image_data(color)}},
        ]}],
    }, timeout=httpx.Timeout(timeout, connect=2))
    response.raise_for_status()
    return decode_output(response.json())


def verify_assets(args, evidence):
    verified = evidence["verified_assets"] = {}
    for name, expected in PINNED.items():
        with getattr(args, name).open("rb") as file:
            actual = file_digest(file, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Unexpected pinned asset hash: {name}.")
        verified[name] = actual


def qualify(args, evidence):
    from app.processes import start_owned_process
    from app.windows_process import ExtendedLimits, check, query_job

    if not check_capacity(evidence, "available_before_version_probe"):
        return
    evidence["binary_version"] = subprocess.check_output([str(args.server), "--version"], stderr=subprocess.STDOUT,
                                                        timeout=5, text=True).strip()
    with socket.socket() as port_probe:
        port_probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]
    token = secrets.token_urlsafe(24)
    command = [args.server, "--model", args.model, "--mmproj", args.projector, "--alias", "evaluator-smoke",
               "--host", "127.0.0.1", "--port", str(port), "--api-key", token, "--ctx-size", "4096",
               "--threads", "3", "--parallel", "1", "--n-gpu-layers", "0", "--no-mmproj-offload", "--log-disable"]
    cancel = Event()
    start = time.monotonic()
    deadline = start + 240
    environment = {name: value for name, value in os.environ.items() if not (
        name.upper().startswith("LLAMA_") or name.upper().endswith("_PROXY")
    )}
    environment["CUDA_VISIBLE_DEVICES"] = "-1"
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, follow_redirects=False,
                      headers={"Authorization": f"Bearer {token}"}, timeout=httpx.Timeout(90, connect=2)) as client:
        if not check_capacity(evidence, "available_before_launch"):
            return
        with start_owned_process(command, args.output, "provider", cancel, 8, lambda: None, env=environment) as owned:
            evidence["provider_launched"] = True
            while time.monotonic() - start < 60:
                try:
                    if client.get("/v1/models", timeout=2).is_success:
                        break
                except httpx.TransportError:
                    pass
                if owned.poll() is not None:
                    raise RuntimeError("Provider stopped before readiness.")
                time.sleep(0.2)
            else:
                raise RuntimeError("Provider exceeded startup budget.")
            evidence["startup_seconds"] = round(time.monotonic() - start, 3)
            evidence["frames"] = []
            for color in COLORS:
                started = time.monotonic()
                time_left = min(90, deadline - started - 15)
                if time_left <= 0:
                    raise RuntimeError("No time remains for a bounded inference request.")
                result = request_color(client, color, time_left)
                evidence["frames"].append({"expected": color, "observed": result,
                                           "seconds": round(time.monotonic() - started, 3)})
                if result != color:
                    raise ValueError("Provider did not distinguish the two controlled frames.")
            stats = ExtendedLimits()
            check(query_job(owned.containment.handle, 9, ctypes.byref(stats), ctypes.sizeof(stats), None))
            evidence["peak_job_commit_mib"] = round(stats.memory[3] / MIB, 2)
            evidence["cpu_only"] = True
            with ThreadPoolExecutor(max_workers=1) as pool:
                in_flight = pool.submit(request_color, client, "red", 5)
                try:
                    in_flight.result(timeout=0.1)
                except WaitTimeout:
                    cancel.set()
                    owned.containment.cleanup(8)
                    try:
                        in_flight.result(timeout=5)
                    except httpx.TransportError:
                        evidence["cancelled_in_flight"] = True
                if not evidence.get("cancelled_in_flight"):
                    raise RuntimeError("The cancellation probe did not interrupt an in-flight response.")
    with socket.socket() as probe:
        probe.settimeout(0.3)
        evidence["provider_listener_closed"] = probe.connect_ex(("127.0.0.1", port)) != 0
    evidence["elapsed_seconds"] = round(time.monotonic() - start, 3)
    cleaned = [json.loads(line) for line in (args.output / "processes.jsonl").read_text().splitlines()
               if '"cleaned"' in line]
    evidence["cleanup_confirmed"] = bool(cleaned and cleaned[-1]["active_processes"] == 0)
    if not evidence["provider_listener_closed"] or not evidence["cleanup_confirmed"] or evidence["elapsed_seconds"] > 240:
        raise RuntimeError("Provider cleanup or overall deadline did not pass.")
    evidence["status"] = "QUALIFIED_SMOKE"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINNED, "output"):
        parser.add_argument(f"--{name}", required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--preflight-only", action="store_true", help="Verify assets and capacity without executing the server.")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    evidence = {
        "required": MINIMUM, "provider_launched": False,
        "mode": "preflight" if args.preflight_only else "qualification",
        "host": {
            "os": platform.system(), "os_release": platform.release(), "os_version": platform.version(),
            "architecture": platform.machine(), "processor": platform.processor(),
            "logical_cpus": os.cpu_count(), "python": platform.python_version(),
        },
    }
    try:
        if sys.platform != "win32":
            raise RuntimeError("Native Windows is required for qualification.")
        verify_assets(args, evidence)
        validate_negative_responses()
        evidence["negative_responses_rejected"] = True
        if check_capacity(evidence, "available"):
            if args.preflight_only:
                evidence["status"] = "PREFLIGHT_READY"
            else:
                qualify(args, evidence)
    except (OSError, ValueError, RuntimeError, httpx.HTTPError, subprocess.SubprocessError) as exc:
        evidence.update(status="FAILED", error_type=type(exc).__name__)
    finally:
        (args.output / "result.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(evidence["status"])
    return {"QUALIFIED_SMOKE": 0, "PREFLIGHT_READY": 0, "RESOURCE_UNAVAILABLE": 3}.get(evidence["status"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
