"""Translate the limited Ollama API Clips Kitty uses to loopback llama.cpp inference."""
import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sys
import time
import urllib.error
import urllib.request

from .selection_http import post_json

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))




def _candidate_selection(body, upstream_url, model_name):
    selection = body["candidate_selection"]
    ids = selection.get("ids") if isinstance(selection, dict) else None
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 8
            or any(not isinstance(key, str) or not re.fullmatch(r"r(?:0[1-9]|1[0-2])-s0[1-8]", key)
                   for key in ids)
            or len({key[:3] for key in ids}) != 1 or len(set(ids)) != len(ids)
            or not isinstance(body.get("prompt"), str) or body.get("stream") is not False):
        return 400, {"error": "invalid_selection_request"}
    deadline = selection.get("deadline")
    remaining = selection.get("remaining_seconds")
    if any(type(value) not in (int, float) or not -1e15 < value < 1e15
           for value in (deadline, remaining)):
        return 400, {"error": "invalid_selection_deadline"}
    now = time.monotonic()
    upstream_deadline = min(deadline, now + remaining, now + 160)
    schema = {
        "type": "object",
        "properties": {"selection": {"type": "string", "enum": [*ids, "none"]}},
        "required": ["selection"],
        "additionalProperties": False,
    }
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": body["prompt"]}],
        "max_tokens": 64,
        "temperature": 0.4,
        "stream": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "clip_selection", "strict": True, "schema": schema},
        },
    }
    try:
        status, answer = post_json(upstream_url, payload, upstream_deadline)
        if status != 200:
            return 502, {"error": "selection_provider_http_error", "status": status}
        choice = answer["choices"][0]
        finish = choice["finish_reason"]
        usage = answer["usage"]
        response = choice["message"]["content"]
        if (not isinstance(finish, str)
                or any(type(usage[name]) is not int or usage[name] < 0
                       for name in ("prompt_tokens", "completion_tokens"))
                or (not isinstance(response, str) and finish != "length")):
            raise ValueError("invalid provider envelope")
    except TimeoutError:
        return 504, {"error": "selection_budget_exhausted"}
    except (OSError, http.client.HTTPException):
        return 502, {"error": "selection_provider_transport_error"}
    except (KeyError, IndexError, TypeError, ValueError):
        return 502, {"error": "selection_provider_contract_error"}
    return 200, {
        "response": response,
        "done": True,
        "model": model_name,
        "finish_reason": finish,
        "prompt_eval_count": usage["prompt_tokens"],
        "eval_count": usage["completion_tokens"],
        "completion_limit": 64,
    }


def make_handler(model_name: str, upstream_url: str, candidate_id_selection: bool = False):
    class Bridge(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))
            sys.stderr.flush()

        def reply(self, code: int, body: dict):
            raw = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            if self.path == "/api/tags":
                self.reply(200, {"models": [{"name": model_name, "model": model_name}]})
            else:
                self.reply(404, {"error": "unsupported bridge route"})

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/show":
                self.reply(200, {"capabilities": ["completion"]})
                return
            if self.path != "/api/generate" or body.get("model") not in {model_name, f"{model_name}:latest"}:
                self.reply(404, {"error": "unsupported bridge route or model"})
                return
            if body.get("images"):
                self.reply(400, {"error": "model is text-only"})
                return
            if candidate_id_selection and "candidate_selection" in body:
                self.reply(*_candidate_selection(body, upstream_url, model_name))
                return
            options = body.get("options", {})
            payload = {
                "model": model_name,
                "messages": [{"role": "user", "content": body["prompt"]}],
                "temperature": options.get("temperature", 0.2),
                "max_tokens": options.get("num_predict", 512),
            }
            if body.get("format") == "json":
                payload["response_format"] = {"type": "json_object"}
            req = urllib.request.Request(
                upstream_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            try:
                with _LOCAL_OPENER.open(req, timeout=160) as resp:
                    answer = json.load(resp)["choices"][0]["message"]["content"]
            except (urllib.error.URLError, OSError, KeyError, ValueError, IndexError) as exc:
                self.reply(502, {"error": str(exc)})
                return
            self.reply(200, {"response": answer, "done": True, "model": model_name})

    return Bridge


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Loopback Ollama-compatible bridge for llama.cpp.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--upstream", default="http://127.0.0.1:18034/v1/chat/completions")
    parser.add_argument("--model", default="phase1-local")
    parser.add_argument("--candidate-id-selection", action="store_true")
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Ollama bridge must bind to loopback only.")
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.model, args.upstream, args.candidate_id_selection))
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
