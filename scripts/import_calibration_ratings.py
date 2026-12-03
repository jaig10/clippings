"""Bind two returned blind rating sheets to the exact private calibration MP4s."""

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from scripts.prepare_calibration_raters import RATING_FIELDS
from scripts.verify_calibration_corpus import (
    RUBRIC, index_rows, read_rating, reject_duplicate_fields, require, verify_asset,
)

PACKETS = ("packet-a", "packet-b")


def read_return(data, labels, packet):
    returned = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = returned.fieldnames or []
    require(len(header) == len(RATING_FIELDS) and set(header) == set(RATING_FIELDS), f"{packet}: unexpected columns.")
    ratings = {}
    for index, row in enumerate(returned, 2):
        require(None not in row and all(value is not None for value in row.values()), f"{packet}: invalid row {index}.")
        label = row["label"]
        require(label in labels and label not in ratings, f"{packet}: unknown or duplicate label on row {index}.")
        criteria = {}
        for criterion in RUBRIC:
            score, reason = row[criterion].strip(), row[f"{criterion}_reason"].strip()
            detail = f"{packet} row {index}/{criterion}"
            require(score == "null" or re.fullmatch(r"[0-9]|10", score), f"{detail}: expected 0 to 10 or null.")
            rating = {"score": None if score == "null" else int(score)}
            if reason:
                rating["reason"] = reason
            read_rating(rating, detail)
            criteria[criterion] = rating
        ratings[label] = criteria
    require(ratings.keys() == labels.keys(), f"{packet}: sheet is missing assigned clips.")
    return ratings


def import_ratings(inventory, coordinator_key, packets_dir, returns, rater_ids):
    candidates = index_rows(inventory["clips"], "candidate")
    require(bool(candidates), "The candidate inventory is empty.")
    require(len(set(rater_ids)) == 2 and all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) for name in rater_ids),
            "Use two distinct pseudonymous rater IDs.")
    require(set(coordinator_key) == set(PACKETS), "Unexpected coordinator packet names.")
    require(not (coordinator_key[PACKETS[0]].keys() & coordinator_key[PACKETS[1]].keys()), "Packet labels overlap.")
    entries = {identifier: [] for identifier in candidates}
    submissions = []
    for packet, data, rater_id in zip(PACKETS, returns, rater_ids, strict=True):
        labels = coordinator_key[packet]
        require(len(labels) == len(candidates) and set(labels.values()) == candidates.keys(),
                f"{packet}: coordinator key mismatches candidate inventory.")
        require(all(re.fullmatch(r"[0-9a-f]{24}", label) for label in labels), f"{packet}: invalid opaque label.")
        ratings = read_return(data, labels, packet)
        media = (packets_dir / packet / "clips").resolve()
        for label, identifier in labels.items():
            verify_asset({"path": f"{label}.mp4", "sha256": candidates[identifier]["sha256"]}, media,
                         f"{packet}/{label}")
            entries[identifier].append({"id": rater_id, "criteria": ratings[label]})
        submissions.append({"packet": packet, "rater_id": rater_id, "csv_sha256": sha256(data).hexdigest()})

    result = []
    for identifier, (left, right) in entries.items():
        adjudication = []
        for criterion in RUBRIC:
            first, second = left["criteria"][criterion]["score"], right["criteria"][criterion]["score"]
            if first is not None and second is not None and abs(first - second) > 2:
                adjudication.append(criterion)
        result.append({"id": identifier, "clip_sha256": candidates[identifier]["sha256"],
                       "ratings": [left, right], "requires_adjudication": adjudication})
    return {"status": "IMPORTED_FOR_PRIVATE_REVIEW", "submissions": submissions, "clips": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "packets", "return_a", "return_b", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--rater-a", required=True)
    parser.add_argument("--rater-b", required=True)
    args = parser.parse_args()
    try:
        inventory_bytes = args.inventory.read_bytes()
        coordinator_bytes = (args.packets / "private-coordinator-key.json").read_bytes()
        inventory = json.loads(inventory_bytes, object_pairs_hook=reject_duplicate_fields)
        key = json.loads(coordinator_bytes, object_pairs_hook=reject_duplicate_fields)
        result = import_ratings(inventory, key, args.packets, (args.return_a.read_bytes(), args.return_b.read_bytes()),
                                (args.rater_a, args.rater_b))
        result.update(inventory_sha256=sha256(inventory_bytes).hexdigest(),
                      coordinator_key_sha256=sha256(coordinator_bytes).hexdigest())
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(result, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        parser.exit(1, f"Rating import failed: {exc}\n")
    print(f"Imported both sheets for {len(result['clips'])} candidates into the private review file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
