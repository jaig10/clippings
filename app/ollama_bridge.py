"""Translate the limited Ollama API Clips Kitty uses to loopback llama.cpp inference."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import urllib.error
import urllib.request

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def make_handler(model_name: str, upstream_url: str):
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
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Ollama bridge must bind to loopback only.")
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.model, args.upstream))
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
