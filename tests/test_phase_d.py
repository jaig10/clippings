import hashlib
import json
import os
from threading import Event

import pytest

from app.diagnostics import IntakeError
from app.openshorts import PORT_COMMIT, PORT_TREE, collect_candidates, openshorts_snapshot, transcript_options
from app.settings import OpenShortsSettings


@pytest.mark.skipif(os.name != "nt", reason="OpenShorts runner profile requires Windows")
def test_snapshot_pins_port_and_selects_transcript_for_exact_source(tmp_path):
    configured = {
        key: tmp_path / key
        for key in ("checkout", "git_path", "python_path", "patch_path",
                    "llama_server_path", "llama_model_path", "yolo_model_path", "whisper_model_dir")
    }
    transcript = tmp_path / "transcript.json"
    config = OpenShortsSettings(enabled=True, **configured, external_transcripts={"a" * 64: transcript})
    source = {"stored_path": "sources/id/original.mp4", "sha256": "a" * 64}
    external = openshorts_snapshot(config, source)
    assert external["port_commit"] == PORT_COMMIT and external["port_tree"] == PORT_TREE
    assert external["timeout_seconds"] == 420 and external["workers"] == 1
    assert external["transcript_mode"] == "external" and external["transcript_path"] == str(transcript)
    local = openshorts_snapshot(config, source | {"sha256": "b" * 64})
    assert local["transcript_mode"] == "local_asr" and local["transcript_path"] is None
    with pytest.raises(IntakeError, match="requires a managed MP4"):
        openshorts_snapshot(config, source | {"stored_path": "sources/id/original.webm"})


def test_external_transcript_is_copied_and_does_not_fall_back(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    source = tmp_path / "transcript.json"
    data = b'{"segments":[{"start":0,"end":1,"text":"sample"}]}'
    source.write_bytes(data)
    options = {"transcript_mode": "external", "transcript_path": str(source)}
    arguments, digest = transcript_options(options, raw, Event())
    assert arguments == ["--transcript", str(raw / "external-transcript.json")]
    assert (raw / "external-transcript.json").read_bytes() == data
    assert digest == hashlib.sha256(data).hexdigest()
    source.write_bytes(b'{"segments":[]}')
    with pytest.raises(IntakeError) as failure:
        transcript_options(options, raw, Event())
    assert failure.value.code == "INPUT_REJECTED"


def test_candidates_retain_clip_even_when_optional_metadata_is_unusable(tmp_path):
    output = tmp_path / "raw" / "output"
    output.mkdir(parents=True)
    render = output / "original_clip_1.mp4"
    render.touch()
    second = output / "original_clip_2.mp4"
    second.touch()
    (output / "intermediate.mp4").touch()
    transcript = {"segments": [{"start": 0, "end": 0.9, "text": "sample"}]}
    (output / "original_metadata.json").write_text(json.dumps({
        "shorts": [
            {"start": 0, "end": 0.9, "video_title_for_youtube_short": "First"},
            {"start": 4, "end": 1},
        ],
        "transcript": transcript,
    }), encoding="utf-8")
    provenance = {}
    clips = collect_candidates({"duration_seconds": 2.0}, tmp_path, output, "original", "local_asr",
                              lambda mode, digest: provenance.update(mode=mode, digest=digest))
    assert [clip.path for clip in clips] == [render, second]
    assert clips[0].title == "First" and clips[0].source_start == 0 and clips[0].source_end == 0.9
    assert clips[1].source_start is None and clips[1].source_end is None
    data = (output.parent / "local-asr-transcript.json").read_bytes()
    assert json.loads(data) == transcript
    assert provenance == {"mode": "local_asr", "digest": hashlib.sha256(data).hexdigest()}
