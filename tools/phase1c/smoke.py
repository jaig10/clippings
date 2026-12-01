"""Submit a real, authenticated local SupoClip job and retrieve a clip."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sample, evidence = map(Path, sys.argv[1:])
base = "http://127.0.0.1:8000"
user_id = "phase1c-local-review"
secret = os.environ["BACKEND_AUTH_SECRET"]


def request(route, data=None, content_type=None, binary=False):
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), f"{user_id}:{timestamp}".encode(), hashlib.sha256).hexdigest()
    headers = {"x-supoclip-user-id": user_id, "x-supoclip-ts": timestamp, "x-supoclip-signature": signature}
    if content_type:
        headers["Content-Type"] = content_type
    try:
        with urlopen(Request(base + route, data=data, headers=headers), timeout=35) as r:
            body = r.read()
    except HTTPError as e:
        body = e.read()
        (evidence / "http-error.txt").write_bytes(body)
        raise RuntimeError(f"{route} HTTP {e.code}: {body[:500]!r}") from e
    return body if binary else json.loads(body)


def save(name, value):
    (evidence / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


boundary = "phase1c-video-multipart"
payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="video"; filename="sample.mp4"\r\n'
           'Content-Type: video/mp4\r\n\r\n').encode() + sample.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
upload = request("/upload", payload, f"multipart/form-data; boundary={boundary}")
save("upload.json", upload)
started = time.monotonic()
created = request("/tasks/", json.dumps({
    "source": {"url": upload["video_path"]},
    "processing_mode": "fast",
    "output_format": "vertical",
    "add_subtitles": False,
    "clip_length": "short",
}).encode(), "application/json")
save("create-task.json", created)
task_id = created["task_id"]
route = "/tasks/" + task_id
for attempt in range(120):
    task = request(route)
    save("task-final.json", task)
    status = task.get("status") or (task.get("task") or {}).get("status")
    elapsed = round(time.monotonic() - started, 1)
    with (evidence / "poll.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"time_seconds": elapsed, "status": status}) + "\n")
    if status in {"completed", "complete", "done", "success"}:
        break
    if status in {"error", "failed", "cancelled", "canceled"}:
        raise RuntimeError(f"task {task_id} ended as {status}")
    time.sleep(5)
else:
    raise TimeoutError(f"task {task_id} did not complete before the polling deadline")
inventory = request(route + "/clips")
save("clips.json", inventory)
clip = inventory["clips"][0]
clip_id = clip.get("id") or clip["clip_id"]
output = request(f"{route}/clips/{clip_id}/file", binary=True)
(evidence / "clip.mp4").write_bytes(output)
save("processing.json", {"task": task_id, "clip": clip_id, "processing_seconds": elapsed,
                        "seconds_from_backend_start_to_submission": started - float(os.environ["SUPOCLIP_START_CLOCK"]),
                        "bytes": len(output)})
print(f"Retrieved clip {clip_id}, {len(output)} bytes, processing {elapsed}s", flush=True)
