from copy import deepcopy

import pytest

from scripts.analyze_evaluator_calibration import analyze, highest_three
from scripts.verify_calibration_corpus import RUBRIC, RUBRIC_VERSION


@pytest.fixture
def recorded_calibration():
    sources = [{"id": f"source-{i}", "work_id": f"work-{i}"} for i in range(3)]
    profile = dict(rubric_version=RUBRIC_VERSION, evaluator_version="e1", prompt_version="p1",
                   extraction_asr_version="x1", calibration_version="c1", server_sha256="a" * 64,
                   model_sha256="b" * 64, projector_sha256="c" * 64)
    clips, rows = [], []
    for index in range(24):
        identifier, score = f"clip-{index}", 2 + 2 * (index % 3)
        clip_sha = f"{index:064x}"
        clips.append(dict(id=identifier, split="held_out", source_id=f"source-{index % 3}", sha256=clip_sha,
                          reference={"criteria": dict.fromkeys(RUBRIC, score), "weighted_score_ratio": [score, 1]}))
        rows.append(dict(id=identifier, clip_sha256=clip_sha, outcome="SUCCEEDED", scores=dict.fromkeys(RUBRIC, score)))
    manifest = dict(sources=sources, clips=clips, repeat_clip_ids=[clip["id"] for clip in clips[:12]])
    digest = "d" * 64
    recording = dict(frozen_manifest_sha256=digest, runs=[
        dict(id=f"run-{index}", profile=deepcopy(profile), results=deepcopy(rows[:12] if index else rows))
        for index in range(3)
    ])
    return manifest, digest, recording


def test_hand_calculated_agreement_and_stability(recorded_calibration):
    result = analyze(*recorded_calibration)
    group, = result["groups"]
    assert group["decisive_pairs"] == 192  # Three 8-by-8 comparisons across score levels.
    assert group["nondecisive_pairs"] == 84
    assert group["agreements"] == 192
    assert group["stable_criterion_scores"] == 72
    assert group["criterion_median_absolute_error"] == dict.fromkeys(RUBRIC, 0.0)
    assert group["all_measurement_checks_pass"] is True
    assert group["top_three_overlap"] is None  # Tied at the cutoff.


def test_missing_scores_cannot_improve_pair_or_repeat_agreement(recorded_calibration):
    manifest, digest, recording = recorded_calibration
    for run in recording["runs"]:
        for row in run["results"]:
            if row["scores"]["story"] == 6:
                row.update(outcome="ABSTAINED", scores=dict.fromkeys(RUBRIC))
    group, = analyze(manifest, digest, recording)["groups"]
    assert group["decisive_pairs"] == 192
    assert group["scored_decisive_pairs"] == 64
    assert group["agreements"] == 64
    assert group["repeated_clips"] == 12
    assert group["fully_covered_repeated_clips"] == 8
    assert not group["evidence_checks"]["pairwise"]
    assert not group["evidence_checks"]["repeatability"]


def test_provisional_and_full_reference_groups_stay_separate(recorded_calibration):
    manifest, digest, recording = recorded_calibration
    for clip in manifest["clips"][12:]:
        clip["reference"]["criteria"]["captions"] = None
        row = next(row for row in recording["runs"][0]["results"] if row["id"] == clip["id"])
        row["scores"]["captions"] = None
    by_type = {group["reference_type"]: group for group in analyze(manifest, digest, recording)["groups"]}
    assert set(by_type) == {"full", "provisional"}
    assert all(group["decisive_pairs"] == 48 for group in by_type.values())
    assert not by_type["provisional"]["evidence_checks"]["repeatability"]


def test_independent_error_and_repeatability_thresholds(recorded_calibration):
    manifest, digest, recording = recorded_calibration
    # A consistent upward shift preserves rank order while missing the absolute-error bound.
    for run in recording["runs"]:
        for row in run["results"]:
            row["scores"] = {key: value + 3 for key, value in row["scores"].items()}
    group, = analyze(manifest, digest, recording)["groups"]
    assert group["evidence_checks"] == {"pairwise": True, "criterion_error": False, "repeatability": True}
    # Eight of the planned 72 criterion readings become unstable, dropping below 90%.
    for row in recording["runs"][2]["results"][:8]:
        row["scores"]["editing"] -= 2
    group, = analyze(manifest, digest, recording)["groups"]
    assert group["stable_criterion_scores"] == 64
    assert not group["evidence_checks"]["repeatability"]


@pytest.mark.parametrize("fault, expected", [
    ("manifest", "digest mismatch"), ("sample", "Invalid frozen"), ("run_id", "Duplicate run ID"),
    ("profile", "identical evaluator profile"), ("missing", "exact planned set"),
    ("changed", "changed clip bytes"), ("typed_failure", "outcome conflicts"),
])
def test_rejects_incomplete_or_inconsistent_evidence(recorded_calibration, fault, expected):
    manifest, digest, recording = recorded_calibration
    first, second, _ = recording["runs"]
    if fault == "manifest":
        recording["frozen_manifest_sha256"] = "x"
    elif fault == "sample":
        manifest["repeat_clip_ids"].pop()
    elif fault == "run_id":
        second["id"] = first["id"]
    elif fault == "profile":
        second["profile"]["prompt_version"] = "changed"
    elif fault == "missing":
        second["results"].pop()
    elif fault == "changed":
        first["results"][0]["clip_sha256"] = "changed"
    else:
        first["results"][0]["outcome"] = "FAILED"
    with pytest.raises(ValueError, match=expected):
        analyze(manifest, digest, recording)


def test_top_three_has_no_arbitrary_tie_breaking():
    assert highest_three({"a": 8, "b": 7, "c": 6, "d": 3}) == {"a", "b", "c"}
    assert highest_three({"a": 8, "b": 7, "c": 6, "d": 6}) is None
