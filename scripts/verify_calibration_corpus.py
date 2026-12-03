"""Verify a private Phase E corpus and human-reference freeze. No model calls."""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from app.reviews import RUBRIC, RUBRIC_VERSION

MINIMUM = {"calibration": 18, "held_out": 24}
CORE = {"story", "hook", "framing"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def index_rows(rows, table):
    require(isinstance(rows, list), f"{table} must be a list.")
    indexed = {}
    for row in rows:
        identifier = row["id"]
        require(isinstance(identifier, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", identifier),
                f"Invalid {table} ID.")
        require(identifier not in indexed, f"Duplicate {table} ID {identifier}.")
        indexed[identifier] = row
    return indexed


def verify_asset(asset, root, label):
    path = Path(asset["path"])
    expected = asset["sha256"]
    require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected),
            f"{label}: invalid SHA-256.")
    location = (root / path).resolve()
    require(not path.anchor and location.is_relative_to(root) and location.is_file(),
            f"{label}: asset is missing or outside the media directory.")
    with location.open("rb") as handle:
        require(file_digest(handle, "sha256").hexdigest() == expected, f"{label}: hash mismatch.")
    return expected


def read_rating(rating, label):
    score = rating["score"]
    if score is None:
        reason = rating.get("reason")
        require(isinstance(reason, str) and reason.strip(), f"{label}: null needs a reason.")
    else:
        require(type(score) is int and 0 <= score <= 10, f"{label}: score must be an integer from 0 to 10.")
    return score


def caption_coverage(clip, root, label):
    duration = clip["duration_ms"]
    require(type(duration) is int and duration > 0, f"{label}: invalid measured clip duration.")
    cues = index_rows(clip["caption_cues"], "caption cue")
    frames, cue_spans, speech_spans, thirds = set(), set(), set(), set()
    for identifier, cue in cues.items():
        detail = f"{label}/{identifier}"
        frame, speech = cue["frame"], cue["speech"]
        start, end, at = cue["start_ms"], cue["end_ms"], frame["at_ms"]
        speech_start, speech_end = speech["start_ms"], speech["end_ms"]
        require(all(type(time) is int for time in (start, end, at, speech_start, speech_end))
                and 0 <= start <= at < end <= duration
                and 0 <= speech_start < speech_end <= duration,
                f"{detail}: invalid caption cue or speech timings.")
        require(frame["readable"] is True, f"{detail}: visible cue must be readable.")
        frame_hash = verify_asset(frame, root, detail + "/frame")
        verify_asset(speech, root, detail + "/speech")
        span = (speech_start, speech_end)
        require(frame_hash not in frames and (start, end) not in cue_spans and span not in speech_spans,
                f"{detail}: reused caption or speech observation.")
        frames.add(frame_hash)
        cue_spans.add((start, end))
        speech_spans.add(span)
        thirds.add(3 * at // duration)
    covered = thirds == {0, 1, 2}
    require(clip["visible_caption_evidence"] is covered,
            f"{label}: visible caption evidence requires distinct corroborated cues across all thirds.")
    return covered


def human_reference(clip, label, captions_supported):
    ratings = index_rows(clip["ratings"], "rater")
    require(len(ratings) == 2, f"{label}: exactly two blind original ratings are required.")
    adjudications = clip.get("adjudications", {})
    require(isinstance(adjudications, dict), f"{label}: invalid adjudications.")
    for rating in ratings.values():
        require(set(rating["criteria"]) == set(RUBRIC), f"{label}: each original rating needs every criterion.")
    original_ids = set(ratings)
    expected_adjudications = set()
    reference = {}
    for criterion in RUBRIC:
        detail = f"{label}/{criterion}"
        left, right = (read_rating(rating["criteria"][criterion], detail) for rating in ratings.values())
        if criterion == "captions" and not captions_supported:
            require(left is None and right is None, f"{detail}: no verified visible evidence.")
        score = None
        if left is not None and right is not None:
            if abs(left - right) <= 2:
                score = (left + right) / 2
            else:
                expected_adjudications.add(criterion)
                require(criterion in adjudications, f"{detail}: blind third rating is required.")
                adj = adjudications[criterion]
                adjudicator = adj["rater_id"]
                require(isinstance(adjudicator, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", adjudicator)
                        and adjudicator not in original_ids, f"{detail}: invalid independent adjudicator.")
                score = read_rating(adj, detail)
        reference[criterion] = score
    require(set(adjudications) == expected_adjudications, f"{label}: unexpected adjudication.")
    covered = {key for key, score in reference.items() if score is not None}
    if not CORE <= covered:
        return reference, None, "unscored"
    weighted = sum(Fraction(reference[key]) * RUBRIC[key] for key in covered) / sum(RUBRIC[key] for key in covered)
    return reference, [weighted.numerator, weighted.denominator], "full" if covered == RUBRIC.keys() else "provisional"


def verify_corpus(manifest, root):
    require(manifest.get("rubric_version") == RUBRIC_VERSION and manifest.get("weights") == RUBRIC,
            "Frozen rubric and weights must match the approved version.")
    require(manifest.get("frozen_before_held_out_inference") is True, "Missing freeze attestation.")
    sources = index_rows(manifest["sources"], "source")
    clips = index_rows(manifest["clips"], "clip")
    work_info = {}
    digests = {}
    origins = {}
    for identifier, source in sources.items():
        digest = verify_asset(source, root, identifier)
        work, split, category = source["work_id"], source["split"], source["category"]
        origin = source["origin"]
        require(isinstance(work, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", work) and split in MINIMUM
                and isinstance(category, str) and category.strip() == category and category,
                f"{identifier}: invalid work ID, split or category.")
        require(isinstance(origin, str) and origin and origin.strip() == origin,
                f"{identifier}: missing canonical original-work identifier.")
        require(type(source["duration_ms"]) is int and source["duration_ms"] > 0,
                f"{identifier}: missing positive source duration in milliseconds.")
        require(isinstance(source["authorization"], str) and source["authorization"].strip(),
                f"{identifier}: missing source authorization.")
        require(work_info.setdefault(work, (split, category, origin)) == (split, category, origin)
                and digests.setdefault(digest, work) == work and origins.setdefault(origin, work) == work,
                f"{identifier}: contradictory original-work identity.")

    counts = Counter()
    works = {split: set() for split in MINIMUM}
    clip_categories = {split: Counter() for split in MINIMUM}
    clip_digests = set()
    for identifier, clip in clips.items():
        require(clip["source_id"] in sources, f"{identifier}: unknown source.")
        source = sources[clip["source_id"]]
        split = clip["split"]
        require(split == source["split"] and clip["source_sha256"] == source["sha256"],
                f"{identifier}: source lineage or split mismatch.")
        require(type(clip["start_ms"]) is int and type(clip["end_ms"]) is int
                and 0 <= clip["start_ms"] < clip["end_ms"] <= source["duration_ms"],
                f"{identifier}: invalid source interval.")
        digest = verify_asset(clip, root, identifier)
        require(digest not in clip_digests, f"{identifier}: duplicate clip bytes.")
        clip_digests.add(digest)
        require(isinstance(clip["inclusion_reason"], str) and clip["inclusion_reason"].strip(),
                f"{identifier}: missing inclusion reason.")
        require(clip["ffprobe_passed"] is True and clip["full_decode"] is True,
                f"{identifier}: missing media validation.")
        require(type(clip["caption_track"]) is bool and type(clip["visible_caption_evidence"]) is bool,
                f"{identifier}: missing caption evidence classification.")
        covered = caption_coverage(clip, root, identifier)
        criteria, weighted, reference_type = human_reference(clip, identifier, covered)
        expected = {"criteria": criteria, "weighted_score_ratio": weighted, "type": reference_type}
        # Compare JSON types as well as values so true cannot masquerade as the score 1.
        supplied = clip["reference"]
        require(set(supplied) == expected.keys() and set(supplied["criteria"]) == set(RUBRIC)
                and all(type(value) in (int, float, type(None)) for value in supplied["criteria"].values())
                and (supplied["weighted_score_ratio"] is None or (
                    isinstance(supplied["weighted_score_ratio"], list)
                    and all(type(value) is int for value in supplied["weighted_score_ratio"])))
                and supplied == expected, f"{identifier}: human reference cannot be reproduced.")
        counts[split] += 1
        works[split].add(source["work_id"])
        clip_categories[split][source["category"]] += 1

    summary = {}
    for split, minimum in MINIMUM.items():
        categories = Counter(work_info[work][1] for work in works[split])
        require(counts[split] >= minimum and len(categories) >= 3,
                f"{split}: requires {minimum} clips and at least three categories.")
        summary[split] = {"clips": counts[split], "original_works": len(works[split]),
                          "clips_by_category": dict(sorted(clip_categories[split].items())),
                          "works_by_category": dict(sorted(categories.items()))}
    return summary


def reject_duplicate_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON field {key}.")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("media_root", type=Path)
    args = parser.parse_args()
    try:
        data = args.manifest.read_bytes()
        summary = verify_corpus(json.loads(data, object_pairs_hook=reject_duplicate_fields), args.media_root.resolve())
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
        parser.exit(1, f"Corpus verification failed: {exc}\n")
    print(json.dumps({"manifest_sha256": sha256(data).hexdigest(), "splits": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
