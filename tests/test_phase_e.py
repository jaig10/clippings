from sqlalchemy import text

from test_phase_b import create_source, enqueue, phase_b, running, wait_terminal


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
