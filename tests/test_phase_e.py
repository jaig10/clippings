import json
import pytest
import shutil
from threading import Event
from sqlalchemy import text

import app.jobs as job_module
import app.runner as runner_module
from app.clips import Artifact
from app.diagnostics import IntakeError
from app.grouping import add_clip_to_groups
from app.job_plan import execution_plan
from app.jobs import JobRequest
from app.processes import ProcessCancelled
from test_phase_b import create_source, enqueue, phase_b, poll, running, wait_terminal


@pytest.mark.parametrize(("mode", "payload", "expected"), [
    ("single", {"engines": ["clips_kitty"]}, [("clips_kitty", "primary")]),
    ("compare", {"engines": ["openshorts", "clips_kitty"]},
     [("openshorts", "compare"), ("clips_kitty", "compare")]),
    ("fallback", {"engines": ["openshorts", "clips_kitty"], "fallback_order": ["clips_kitty", "openshorts"]},
     [("clips_kitty", "primary"), ("openshorts", "fallback")]),
    ("shadow", {"engines": ["clips_kitty", "openshorts"], "primary_engine": "openshorts"},
     [("openshorts", "primary"), ("clips_kitty", "shadow")]),
])
def test_mode_plan_preserves_requested_order_and_roles(mode, payload, expected):
    assert execution_plan(JobRequest(source_id="local", mode=mode, **payload)) == expected


@pytest.mark.parametrize(("mode", "payload"), [
    ("single", {"engines": ["clips_kitty", "openshorts"]}),
    ("compare", {"engines": ["clips_kitty", "clips_kitty"]}),
    ("compare", {"engines": ["unknown"]}),
    ("fallback", {"engines": ["openshorts"], "fallback_order": ["clips_kitty"]}),
    ("shadow", {"engines": ["clips_kitty", "openshorts"], "primary_engine": "fixture"}),
])
def test_mode_plan_rejects_invalid_configurations(mode, payload):
    with pytest.raises(IntakeError) as failure:
        execution_plan(JobRequest(source_id="local", mode=mode, **payload))
    assert failure.value.code == "INPUT_REJECTED"


def test_comparison_and_fallback_retain_independent_attempts(phase_b):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    with running(settings):
        for mode, engines, expected in (
            ("compare", ["openshorts", "fixture"], ("PARTIAL_SUCCESS", ["UNAVAILABLE", "SUCCEEDED"])),
            ("fallback", ["openshorts", "fixture"], ("SUCCEEDED", ["UNAVAILABLE", "SUCCEEDED"])),
            ("fallback", ["fixture", "openshorts"], ("SUCCEEDED", ["SUCCEEDED", "SKIPPED"])),
        ):
            request = dict(source_id=source, mode=mode, engines=engines,
                           fallback_order=engines if mode == "fallback" else [])
            response = client.post("/api/v1/jobs", json=request)
            assert response.status_code == 202, response.text
            job_id = response.json()["id"]
            job = wait_terminal(client, job_id)
            assert (job["status"], [item["status"] for item in job["executions"]]) == expected
            assert [item["engine_key"] for item in job["executions"]] == engines
            assert [item["engine_key"] for item in client.get(f"/api/v1/jobs/{job_id}/clips").json()] == ["fixture"]
            if mode == "compare":
                retry = client.post(f"/api/v1/jobs/{job_id}/retry").json()
                assert retry["parent_job_id"] == job_id
                assert [item["engine_key"] for item in retry["executions"]] == ["openshorts"]
                assert wait_terminal(client, retry["id"])["status"] == "FAILED"


@pytest.mark.parametrize("cancel", [False, True])
def test_shadow_primary_published_while_alternative_is_running(phase_b, monkeypatch, cancel):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    settings.engines.clips_kitty.enabled = True
    monkeypatch.setattr("app.resources.available_memory_bytes", lambda: 2 * 1024**3)
    monkeypatch.setattr("app.resources.system_free_bytes", lambda: 3 * 1024**3)
    original_snapshot = job_module.engine_snapshot
    monkeypatch.setattr(job_module, "engine_snapshot", lambda engine, config, source: (
        ("comparison-fixture", {}) if engine == "clips_kitty" else original_snapshot(engine, config, source)
    ))
    entered, release = Event(), Event()

    def alternative(source, raw, logs, storage, snapshot, token, grace, assert_owner):
        entered.set()
        try:
            while not release.wait(0.05):
                if token.is_set():
                    raise ProcessCancelled
            assert_owner()
            clip = raw / "alternative.mp4"
            shutil.copyfile(storage.root / source["stored_path"], clip)
            return 0, [Artifact(clip)]
        finally:
            release.set()

    monkeypatch.setattr(runner_module, "produce_clips_kitty", alternative)
    response = client.post("/api/v1/jobs", json={
        "source_id": source, "mode": "shadow", "engines": ["clips_kitty", "fixture"], "primary_engine": "fixture",
    })
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    with running(settings):
        try:
            assert entered.wait(15)
            early = client.get(f"/api/v1/jobs/{job_id}").json()
            assert early["status"] == "RUNNING" and early["primary_status"] == "SUCCEEDED" and early["primary_finished_at"]
            assert [item["role"] for item in early["executions"]] == ["primary", "shadow"]
            assert [item["engine_key"] for item in client.get(f"/api/v1/jobs/{job_id}/clips").json()] == ["fixture"]
            if cancel:
                assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 202
                assert release.wait(8)
            else:
                release.set()
            assert wait_terminal(client, job_id)["status"] == ("CANCELLED" if cancel else "SUCCEEDED")
        finally:
            release.set()
    clips = client.get(f"/api/v1/jobs/{job_id}/clips").json()
    assert {item["engine_key"] for item in clips} == ({"fixture"} if cancel else {"fixture", "clips_kitty"})


def test_resource_preflight_refuses_launch_and_preserves_fallback(phase_b, monkeypatch):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    settings.engines.clips_kitty.enabled = True
    original_snapshot = job_module.engine_snapshot
    monkeypatch.setattr(job_module, "engine_snapshot", lambda engine, config, source: (
        ("resource-fixture", {}) if engine == "clips_kitty" else original_snapshot(engine, config, source)
    ))
    monkeypatch.setattr("app.resources.available_memory_bytes", lambda: 1)
    monkeypatch.setattr("app.resources.system_free_bytes", lambda: 3 * 1024**3)
    monkeypatch.setattr(runner_module, "produce_clips_kitty", lambda *args: pytest.fail("Engine was launched"))
    queued = client.post("/api/v1/jobs", json={"source_id": source, "mode": "fallback",
                         "engines": ["clips_kitty", "fixture"], "fallback_order": ["clips_kitty", "fixture"]})
    assert queued.status_code == 202, queued.text
    identifier = queued.json()["id"]
    with running(settings):
        job = wait_terminal(client, identifier)
    first, second = job["executions"]
    assert (job["status"], first["status"], first["error_code"], second["status"]) == (
        "SUCCEEDED", "UNAVAILABLE", "RESOURCE_PREFLIGHT_FAILED", "SUCCEEDED",
    )
    path = settings.app.data_dir / "jobs" / identifier / "executions" / first["id"] / "logs/resource-preflight.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    assert receipt["observed"]["available_memory_bytes"] == 1
    assert receipt["unmet"] == ["available_memory_bytes"]


def test_clip_ranges_and_separate_opaque_blind_review(phase_b):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    job_id = enqueue(client, source).json()["id"]
    with running(settings):
        assert wait_terminal(client, job_id)["status"] == "SUCCEEDED"
    clip, = client.get(f"/api/v1/jobs/{job_id}/clips").json()
    clip_id = clip["id"]
    media = f"/api/v1/clips/{clip_id}/media"
    evaluation = f"/api/v1/clips/{clip_id}/evaluation"
    baseline = client.get(media)
    assert baseline.status_code == 200 and len(baseline.content) == clip["size_bytes"]
    first_bytes = client.get(media, headers={"Range": "bytes=0-15"})
    assert first_bytes.status_code == 206 and first_bytes.content == baseline.content[:16]
    assert first_bytes.headers["content-range"] == f"bytes 0-15/{clip['size_bytes']}"
    assert first_bytes.headers["content-length"] == "16"
    assert client.get(media, headers={"Range": "bytes=-12"}).content == baseline.content[-12:]
    assert client.get(media, headers={"Range": f"bytes={clip['size_bytes']}-"}).status_code == 416
    assert not client.head(media).content
    assert client.put(evaluation, json={"story": 8}).json()["weighted_score"] is None
    assert client.put(evaluation, json={"weighted_score": 9}).status_code == 422
    full_scores = dict(story=8, hook=5, framing=8, captions=6, ending=10, editing=7, decision="selected")
    full = client.put(evaluation, json=full_scores)
    assert full.status_code == 200 and full.json()["weighted_score"] == 7.2
    blocked = client.put(evaluation, json={"story": 1}, headers={"Origin": "https://elsewhere.example"})
    assert blocked.status_code == 403

    session = client.post("/api/v1/review-sessions", json={"clip_ids": [clip_id]}).json()
    session_id = session["id"]
    item, = session["items"]
    label = item["label"]
    assert set(item) == {"label", "evaluation", "media_url"} and item["evaluation"] is None
    assert clip_id not in item["media_url"] and "fixture" not in item["media_url"]
    opaque = client.get(item["media_url"], headers={"Range": "bytes=0-15"})
    assert opaque.status_code == 206 and opaque.content == first_bytes.content
    assert "content-disposition" not in opaque.headers and "location" not in opaque.headers
    assert clip_id not in str(opaque.headers) and "fixture" not in str(opaque.headers)
    assert client.get(item["media_url"].replace(label, clip_id)).status_code == 404
    blind = client.put(f"/api/v1/review-sessions/{session_id}/items/{label}/evaluation", json={"story": 3})
    assert blind.status_code == 200 and blind.json()["story"] == 3
    assert client.get(evaluation).json() == full.json()
    revealed = client.post(f"/api/v1/review-sessions/{session_id}/reveal").json()["items"][0]
    assert revealed["clip_id"] == clip_id and revealed["engine_key"] == "fixture"
    assert revealed["evaluation"]["story"] == 3
    assert client.get(item["media_url"]).status_code == 404

    # A file inside the data root still cannot be served through the clips route unless under clips/.
    (settings.app.data_dir / "outside.mp4").write_bytes(baseline.content)
    with client.app.state.db.write.begin() as db:
        db.execute(text("UPDATE clips SET file_path='outside.mp4' WHERE id=:id"), {"id": clip_id})
    assert client.get(media).status_code == 404


def test_versioned_candidate_groups_preserve_every_clip(phase_b):
    client, settings, _ = phase_b
    source = create_source(phase_b)
    clips = []
    with running(settings):
        for key in ("first", "second"):
            job = enqueue(client, source, key).json()["id"]
            assert wait_terminal(client, job)["status"] == "SUCCEEDED"
            clips.extend(client.get(f"/api/v1/jobs/{job}/clips").json())
    url = f"/api/v1/sources/{source}/candidate-groups"
    exact, = client.get(url).json()
    assert exact["group_type"] == "exact_duplicate" and exact["threshold"] is None
    assert {member["clip_id"] for member in exact["members"]} == {clip["id"] for clip in clips}
    with client.app.state.db.write.begin() as db:
        for clip, start, end in zip(clips, (0, 1), (4, 5)):
            db.execute(text("UPDATE clips SET source_start_seconds=:start,source_end_seconds=:end WHERE id=:id"),
                       dict(start=start, end=end, id=clip["id"]))
        second = clips[1] | {"source_start_seconds": 1, "source_end_seconds": 5}
        add_clip_to_groups(db, second)
        add_clip_to_groups(db, second)
    groups = {item["group_type"]: item for item in client.get(url).json()}
    assert groups["exact_duplicate"] == exact
    overlap = groups["source_overlap"]
    assert overlap["threshold"] == 0.50 and overlap["algorithm_version"] == "1"
    assert len(overlap["members"]) == 2
    assert all(client.get(f"/api/v1/clips/{clip['id']}").is_success for clip in clips)
