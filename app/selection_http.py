"""Absolute-deadline HTTP for the managed IPv4 loopback selection path."""
import http.client
import json
import socket
import threading
import time
from urllib.parse import urlsplit


def post_json(url, payload, deadline):
    endpoint = urlsplit(url)
    if (endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "localhost"}
            or endpoint.username is not None or endpoint.port is None):
        raise ValueError("Structured selection requires an explicit loopback HTTP port.")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("selection_budget_exhausted")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        def interrupt():
            # shutdown also interrupts a read through HTTPResponse's socket file.
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

        class LoopbackConnection(http.client.HTTPConnection):
            def connect(self):
                sock.settimeout(self.timeout)
                sock.connect(("127.0.0.1", self.port))
                self.sock = sock

        connection = LoopbackConnection(endpoint.hostname, endpoint.port, timeout=remaining)
        timer = threading.Timer(remaining, interrupt)
        timer.daemon = True
        timer.start()
        try:
            connection.request(
                "POST", endpoint.path or "/", json.dumps(payload).encode("utf-8"),
                {"Content-Type": "application/json", "Connection": "close"},
            )
            with connection.getresponse() as response:
                raw = response.read(65537)
                if len(raw) > 65536:
                    raise ValueError("Oversized structured response.")
                result = response.status, json.loads(raw)
            if time.monotonic() >= deadline:
                raise TimeoutError("selection_budget_exhausted")
            return result
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if time.monotonic() >= deadline:
                raise TimeoutError("selection_budget_exhausted") from exc
            raise
        finally:
            timer.cancel()
            connection.close()
            timer.join()
