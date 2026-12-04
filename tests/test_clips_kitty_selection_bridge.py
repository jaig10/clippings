from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
import time

import pytest

from app.ollama_bridge import make_handler
from app.selection_http import post_json


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def provider(requests, answer=None, delivery=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            raw = json.dumps(answer).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            try:
                if delivery == "stall":
                    time.sleep(1.2)
                if delivery == "trickle":
                    for byte in raw:
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        time.sleep(0.035)
                else:
                    self.wfile.write(raw)
            except OSError:
                pass

    return Handler


def request(deadline, remaining=2):
    return {
        "model": "fixture",
        "prompt": "fixture",
        "stream": False,
        "candidate_selection": {
            "ids": ["r01-s01", "r01-s02"],
            "deadline": deadline,
            "remaining_seconds": remaining,
        },
    }


def completion(finish, tokens, answer):
    return {
        "choices": [{"message": {"content": answer}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 111, "completion_tokens": tokens},
    }


@pytest.mark.parametrize("finish,tokens,answer", [
    ("stop", 15, '{"selection":"r01-s02"}'),
    ("length", 64, '{"selection":'),
])
def test_schema_limit_and_provider_envelope(finish, tokens, answer):
    calls = []
    with serve(provider(calls, completion(finish, tokens, answer))) as upstream:
        with serve(make_handler("fixture", upstream + "/v1/chat/completions", True)) as bridge:
            deadline = time.monotonic() + 3
            status, response = post_json(bridge + "/api/generate", request(deadline), deadline)
    assert status == 200
    assert response == dict(response=answer, finish_reason=finish, eval_count=tokens,
                            prompt_eval_count=111, completion_limit=64, done=True, model="fixture")
    assert len(calls) == 1
    schema = calls[0]["response_format"]["json_schema"]
    assert schema == {"name": "clip_selection", "strict": True, "schema": {
        "type": "object",
        "properties": {"selection": {"type": "string", "enum": ["r01-s01", "r01-s02", "none"]}},
        "required": ["selection"],
        "additionalProperties": False,
    }}
    assert calls[0]["max_tokens"] == 64


@pytest.mark.parametrize("delivery", ["stall", "trickle"])
def test_absolute_bridge_deadline(delivery):
    calls = []
    with serve(provider(calls, completion("stop", 15, '{"selection":"none"}'), delivery)) as upstream:
        with serve(make_handler("fixture", upstream + "/v1/chat/completions", True)) as bridge:
            started = time.monotonic()
            deadline = started + 2
            status, response = post_json(bridge + "/api/generate", request(deadline, 0.25), deadline)
            assert time.monotonic() - started < 1.0
    assert status == 504
    assert response["error"] == "selection_budget_exhausted"
    assert len(calls) == 1


@pytest.mark.parametrize("delivery", ["stall", "trickle"])
def test_absolute_engine_client_deadline(delivery):
    calls = []
    with serve(provider(calls, {"reply": "a" * 80}, delivery)) as upstream:
        started = time.monotonic()
        with pytest.raises(TimeoutError, match="selection_budget_exhausted"):
            post_json(upstream + "/api/generate", {}, started + 0.25)
        assert time.monotonic() - started < 1.0
    assert len(calls) == 1


@pytest.mark.parametrize("kind", ["bad_ids", "expired", "bad_envelope", "legacy"])
def test_invalid_request_and_feature_off(kind):
    calls = []
    with serve(provider(calls, {"choices": [{"message": {"content": "{}"}}]})) as upstream:
        with serve(make_handler("fixture", upstream + "/v1/chat/completions", kind != "legacy")) as bridge:
            deadline = time.monotonic() + 3
            body = request(deadline)
            if kind == "bad_ids":
                body["candidate_selection"]["ids"].append("r02-s01")
            if kind == "expired":
                body["candidate_selection"]["deadline"] = time.monotonic() - 1
            if kind == "legacy":
                body = {"model": "fixture", "prompt": "fixture", "format": "json"}
            status, response = post_json(bridge + "/api/generate", body, deadline)

    assert status == {"bad_ids": 400, "expired": 504, "bad_envelope": 502, "legacy": 200}[kind]
    assert len(calls) == int(kind in {"bad_envelope", "legacy"})
    if kind == "legacy":
        assert response == {"response": "{}", "done": True, "model": "fixture"}
        assert calls[0]["response_format"] == {"type": "json_object"}
    if kind == "bad_envelope":
        assert response["error"] == "selection_provider_contract_error"
