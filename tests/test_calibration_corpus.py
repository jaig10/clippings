from hashlib import sha256

import pytest

from scripts.verify_calibration_corpus import RUBRIC, RUBRIC_VERSION, human_reference, verify_corpus


def rating(rater, score):
    return {"id": rater, "criteria": {key: {"score": score} for key in RUBRIC}}


def asset(root, name):
    payload = name.encode()
    (root / name).write_bytes(payload)
    return {"path": name, "sha256": sha256(payload).hexdigest()}


def caption_cues(root, prefix):
    transcript = asset(root, prefix + "-transcript")
    return [
        {"id": f"cue-{start}", "start_ms": start, "end_ms": start + 50,
         "frame": {**asset(root, f"{prefix}-frame-{start}"), "at_ms": start + 10, "readable": True},
         "speech": {**transcript, "start_ms": start - 5, "end_ms": start + 40}}
        for start in (100, 450, 800)
    ]


@pytest.fixture
def corpus(tmp_path):
    sources, clips = [], []
    for split, count in (("calibration", 18), ("held_out", 24)):
        for category in ("animation", "interview", "reporting"):
            source_id = f"{split}-{category}"
            source = {**asset(tmp_path, source_id), "id": source_id, "work_id": source_id,
                      "origin": f"fixture:{source_id}", "split": split, "category": category,
                      "authorization": "Synthetic verifier fixture", "duration_ms": 1000}
            sources.append(source)
            for index in range(count // 3):
                clip_id = f"{source_id}-{index}"
                clips.append({**asset(tmp_path, clip_id), "id": clip_id, "split": split,
                              "start_ms": 0, "end_ms": 1000, "source_id": source_id,
                              "source_sha256": source["sha256"], "inclusion_reason": "Verifier fixture",
                              "ffprobe_passed": True, "full_decode": True, "caption_track": False,
                              "duration_ms": 1000, "visible_caption_evidence": True,
                              "caption_cues": caption_cues(tmp_path, clip_id),
                              "ratings": [rating("a", 7), rating("b", 8)],
                              "reference": {"criteria": dict.fromkeys(RUBRIC, 7.5), "weighted_score_ratio": [15, 2],
                                            "type": "full"}})
    return {"rubric_version": RUBRIC_VERSION, "weights": RUBRIC, "frozen_before_held_out_inference": True,
            "sources": sources, "clips": clips}


def test_verified_split_counts(corpus, tmp_path):
    summary = verify_corpus(corpus, tmp_path)
    assert summary["calibration"]["clips"] == 18
    assert summary["held_out"]["clips"] == 24
    assert summary["held_out"]["original_works"] == 3
    assert summary["held_out"]["clips_by_category"] == dict.fromkeys(("animation", "interview", "reporting"), 8)


@pytest.mark.parametrize("fault, message", [
    ("missing_clip", "requires 24 clips"), ("relabel_source", "contradictory original-work"),
    ("tamper", "hash mismatch"), ("dup_clip", "Duplicate clip ID"),
    ("lost_rating", "two blind original ratings"), ("wrong_reference", "cannot be reproduced"),
    ("missing_caption_evidence", "no verified visible evidence"),
    ("two_cues", "across all thirds"), ("wrong_third", "across all thirds"),
    ("sidecar_only", "across all thirds"), ("wrong_speech_hash", "hash mismatch"),
    ("unreadable", "visible cue must be readable"), ("wrong_reference_type", "cannot be reproduced"),
])
def test_verify_fails_closed(corpus, tmp_path, fault, message):
    clip = corpus["clips"][0]
    if fault == "missing_clip":
        corpus["clips"].pop()
    elif fault == "relabel_source":
        corpus["sources"][-1]["origin"] = corpus["sources"][0]["origin"]
    elif fault == "tamper":
        (tmp_path / clip["path"]).write_bytes(b"changed bytes")
    elif fault == "dup_clip":
        corpus["clips"].append(clip)
    elif fault == "lost_rating":
        clip["ratings"].pop()
    elif fault == "wrong_reference":
        clip["reference"]["weighted_score_ratio"] = [7, 1]
    elif fault == "missing_caption_evidence":
        clip["visible_caption_evidence"] = False
        clip["caption_cues"] = []
    elif fault == "two_cues":
        clip["caption_cues"].pop()
    elif fault == "wrong_third":
        cue = clip["caption_cues"][2]
        cue.update(start_ms=200, end_ms=250)
        cue["frame"]["at_ms"] = 220
    elif fault == "sidecar_only":
        clip.update(caption_track=True, caption_cues=[])
    elif fault == "wrong_speech_hash":
        clip["caption_cues"][0]["speech"]["sha256"] = "f" * 64
    elif fault == "unreadable":
        clip["caption_cues"][0]["frame"]["readable"] = False
    else:
        clip["reference"]["type"] = "provisional"
    with pytest.raises(ValueError, match=message):
        verify_corpus(corpus, tmp_path)


def test_missing_and_adjudicated_criteria_use_original_independent_ratings():
    first, second = rating("a", 8), rating("b", 8)
    first["criteria"]["captions"] = {"score": None, "reason": "Speech alignment unclear"}
    second["criteria"]["editing"] = {"score": 3}
    clip = {"ratings": [first, second]}
    with pytest.raises(ValueError, match="blind third rating"):
        human_reference(clip, "fixture", captions_supported=True)
    clip["adjudications"] = {"editing": {"rater_id": "a", "score": 5}}
    with pytest.raises(ValueError, match="invalid independent adjudicator"):
        human_reference(clip, "fixture", captions_supported=True)
    clip["adjudications"]["editing"]["rater_id"] = "c"
    scores, weighted, kind = human_reference(clip, "fixture", captions_supported=True)
    assert scores["captions"] is None
    assert scores["editing"] == 5
    assert weighted == [130, 17]
    assert kind == "provisional"
