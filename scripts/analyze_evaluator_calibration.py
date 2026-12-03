"""Measure recorded Phase E held-out results against verified references without model calls."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from statistics import median

from scripts.verify_calibration_corpus import (
    CORE, RUBRIC, RUBRIC_VERSION, index_rows, reject_duplicate_fields, require, verify_corpus,
)

PROFILE_FIELDS = {"rubric_version", "evaluator_version", "prompt_version", "extraction_asr_version",
                  "calibration_version", "server_sha256", "model_sha256", "projector_sha256"}
OUTCOMES = {"SUCCEEDED", "ABSTAINED", "FAILED", "CANCELLED", "INTERRUPTED"}


def subset(scores):
    return tuple(key for key in RUBRIC if scores[key] is not None)


def weighted(scores, keys):
    return sum(Fraction(scores[key]) * RUBRIC[key] for key in keys) / sum(RUBRIC[key] for key in keys)


def validate_run(run, clips, expected):
    rows = index_rows(run["results"], "result")
    require(rows.keys() == expected, "A run must cover its exact planned set, including typed failures.")
    for identifier, row in rows.items():
        require(row["clip_sha256"] == clips[identifier]["sha256"], f"{identifier}: changed clip bytes.")
        require(row["outcome"] in OUTCOMES, f"{identifier}: invalid outcome.")
        scores = row["scores"]
        require(scores.keys() == RUBRIC.keys() and all(
            value is None or type(value) is int and 0 <= value <= 10 for value in scores.values()
        ), f"{identifier}: invalid recorded score.")
        require(bool(subset(scores)) == (row["outcome"] == "SUCCEEDED"),
                f"{identifier}: terminal outcome conflicts with scores.")
    return rows


def highest_three(values):
    ordered = sorted(values, key=values.get, reverse=True)
    if len(ordered) < 3 or len(ordered) > 3 and values[ordered[2]] == values[ordered[3]]:
        return None
    return set(ordered[:3])


def metric_group(keys, group, clips, works, primary, repeat_sample, runs):
    human = {key: Fraction(*clips[key]["reference"]["weighted_score_ratio"]) for key in group}
    comparable = [key for key in group if subset(primary[key]["scores"]) == keys]
    model = {key: weighted(primary[key]["scores"], keys) for key in comparable}
    pairs = [(a, b) for a, b in combinations(group, 2) if abs(human[a] - human[b]) >= Fraction(3, 2)]
    scored_pairs = [(a, b) for a, b in pairs if a in model and b in model]
    agreements = sum((human[a] - human[b]) * (model[a] - model[b]) > 0 for a, b in scored_pairs)
    errors = {key: median([abs(Fraction(clips[clip]["reference"]["criteria"][key]) - primary[clip]["scores"][key])
                           for clip in comparable]) if comparable else None for key in keys}

    repeated = sorted(set(group) & repeat_sample)
    fully_repeated = [clip for clip in repeated if all(subset(run[clip]["scores"]) == keys for run in runs)]
    stable = 0
    for clip in fully_repeated:
        for key in keys:
            readings = [run[clip]["scores"][key] for run in runs]
            stable += max(readings) - min(readings) <= 1
    repeat_denominator = len(repeated) * len(keys)
    top_human = highest_three(human)
    top_model = highest_three(model) if len(model) == len(human) else None
    checks = {
        "pairwise": len(pairs) >= 30 and agreements * 4 >= len(pairs) * 3,
        "criterion_error": len(comparable) >= 12 and all(error is not None and error <= 2 for error in errors.values()),
        "repeatability": len(repeated) >= 12 and stable * 10 >= repeat_denominator * 9,
    }
    return {
        "criteria": list(keys), "reference_type": "full" if len(keys) == len(RUBRIC) else "provisional",
        "held_out_references": len(group), "matching_score_vectors": len(comparable),
        "decisive_pairs": len(pairs), "scored_decisive_pairs": len(scored_pairs), "agreements": agreements,
        "agreement_fraction": agreements / len(pairs) if len(pairs) >= 30 else None,
        "nondecisive_pairs": len(group) * (len(group) - 1) // 2 - len(pairs),
        "decisive_original_works": len({works[clip] for pair in pairs for clip in pair}),
        "decisive_pairs_within_original": sum(works[a] == works[b] for a, b in pairs),
        "criterion_median_absolute_error": {key: float(value) if value is not None else None for key, value in errors.items()},
        "criterion_sample_size": len(comparable), "repeated_clips": len(repeated),
        "fully_covered_repeated_clips": len(fully_repeated), "stable_criterion_scores": stable,
        "planned_repeat_criterion_scores": repeat_denominator,
        "repeatability_fraction": stable / repeat_denominator if len(repeated) >= 12 else None,
        "top_three_overlap": len(top_human & top_model) if top_human is not None and top_model is not None else None,
        "evidence_checks": checks, "all_measurement_checks_pass": all(checks.values()),
    }


def analyze(manifest, manifest_digest, recording):
    require(recording["frozen_manifest_sha256"] == manifest_digest, "Frozen manifest digest mismatch.")
    clips = {clip["id"]: clip for clip in manifest["clips"] if clip["split"] == "held_out"}
    raw_repeat_ids = manifest["repeat_clip_ids"]
    repeat_sample = set(raw_repeat_ids)
    require(isinstance(raw_repeat_ids, list) and len(raw_repeat_ids) == len(repeat_sample)
            and len(repeat_sample) >= 12 and repeat_sample <= clips.keys(), "Invalid frozen held-out repeat sample.")
    run_list = recording["runs"]
    require(len(index_rows(run_list, "run")) == 3, "Exactly three distinct recorded runs are required.")
    profile = run_list[0]["profile"]
    require(profile.keys() == PROFILE_FIELDS and profile["rubric_version"] == RUBRIC_VERSION and all(
        isinstance(value, str) and (re.fullmatch(r"[0-9a-f]{64}", value) if key.endswith("sha256") else value.strip())
        for key, value in profile.items()
    ), "Incomplete evaluator profile identity.")
    require(all(run["profile"] == profile for run in run_list), "Repeat runs must use the identical evaluator profile.")
    runs = [validate_run(run, clips, clips.keys() if index == 0 else repeat_sample)
            for index, run in enumerate(run_list)]
    sources = {source["id"]: source["work_id"] for source in manifest["sources"]}
    works = {identifier: sources[clip["source_id"]] for identifier, clip in clips.items()}
    groups = defaultdict(list)
    for identifier, clip in clips.items():
        keys = subset(clip["reference"]["criteria"])
        if CORE <= set(keys):
            groups[keys].append(identifier)
    primary = runs[0]
    return {
        "frozen_manifest_sha256": manifest_digest, "profile": profile,
        "run_ids": [run["id"] for run in run_list], "held_out_clips": len(clips),
        "held_out_original_works": len(set(works.values())), "frozen_repeat_clips": len(repeat_sample),
        "primary_outcomes": dict(Counter(result["outcome"] for result in primary.values())),
        "criterion_model_coverage": {key: sum(result["scores"][key] is not None for result in primary.values()) for key in RUBRIC},
        "no_rankable_human_reference": len(clips) - sum(map(len, groups.values())),
        "uncertainty": "Decisive pairs can share clips or originals. Rates describe this held-out sample, not independent trials.",
        "groups": [metric_group(keys, groups[keys], clips, works, primary, repeat_sample, runs) for keys in sorted(groups)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("media_root", type=Path)
    parser.add_argument("recording", type=Path)
    args = parser.parse_args()
    try:
        manifest_bytes = args.manifest.read_bytes()
        manifest = json.loads(manifest_bytes, object_pairs_hook=reject_duplicate_fields)
        verify_corpus(manifest, args.media_root.resolve())
        result_bytes = args.recording.read_bytes()
        recording = json.loads(result_bytes, object_pairs_hook=reject_duplicate_fields)
        report = analyze(manifest, sha256(manifest_bytes).hexdigest(), recording)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(1, f"Calibration analysis failed: {exc}\n")
    print(json.dumps({"recording_sha256": sha256(result_bytes).hexdigest(), **report}, indent=2))


if __name__ == "__main__":
    main()
