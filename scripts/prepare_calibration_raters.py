"""Create two private blind-rating packets from a verified candidate inventory."""

import argparse
import csv
import json
from pathlib import Path
from secrets import SystemRandom, token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory

from scripts.verify_calibration_corpus import RUBRIC, index_rows, reject_duplicate_fields, require, verify_asset

DOCUMENT = Path(__file__).resolve().parents[1] / "docs" / "PHASE_E_EVALUATOR_DECISION.md"
RATING_FIELDS = ["label", *(field for criterion in RUBRIC for field in (criterion, f"{criterion}_reason"))]


def write_packet(directory, candidates, media_root, rubric, used_labels):
    directory.mkdir()
    media = directory / "clips"
    media.mkdir()
    order = list(candidates)
    SystemRandom().shuffle(order)
    key = {}
    for identifier in order:
        candidate = candidates[identifier]
        label = token_hex(12)
        while label in used_labels:
            label = token_hex(12)
        used_labels.add(label)
        filename = f"{label}.mp4"
        copyfile(media_root / candidate["path"], media / filename)
        verify_asset({"path": filename, "sha256": candidate["sha256"]}, media, "Rater clip")
        key[label] = identifier

    with (directory / "ratings.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(RATING_FIELDS)
        writer.writerows([label, *([""] * (len(RATING_FIELDS) - 1))] for label in key)

    items = "\n".join(f"<li><a href='clips/{label}.mp4'>{label}</a></li>" for label in key)
    (directory / "clips.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Clips</title><h1>Clips</h1><ol>\n" + items + "\n</ol>\n",
        encoding="utf-8",
    )
    (directory / "instructions.md").write_text(
        "# Blind clip ratings\n\n"
        "Open `clips.html` to watch each clip, and enter its scores on the matching row in `ratings.csv`. "
        "Enter an integer from 0 to 10 for each supported criterion. Enter `null` and a specific reason "
        "if the evidence is insufficient. A blank score is unfinished. Keep the labels unchanged. "
        "Return the completed CSV privately to the coordinator. Complete your ratings independently and "
        "avoid discussing individual clips or looking up the originals before submission.\n\n" + rubric,
        encoding="utf-8",
    )
    return key


def prepare_packets(inventory, media_root, output):
    candidates = index_rows(inventory["clips"], "candidate")
    require(bool(candidates), "The candidate inventory is empty.")
    require(not output.exists(), "The packet output path already exists.")
    digests = set()
    for identifier, candidate in candidates.items():
        require(Path(candidate["path"]).suffix.lower() == ".mp4", f"{identifier}: expected a validated MP4.")
        digest = verify_asset(candidate, media_root, identifier)
        require(digest not in digests, f"{identifier}: duplicate candidate bytes.")
        digests.add(digest)
    decision = DOCUMENT.read_text(encoding="utf-8")
    start = decision.index("## Evidence requirements and scoring anchors")
    end = decision.index("## Stored result and ranking", start)
    rubric = decision[start:end]
    # Stage both packets and the separate coordinator key before publishing the directory.
    with TemporaryDirectory(prefix="calibration-raters-", dir=output.parent) as temp:
        staging = Path(temp) / "packets"
        staging.mkdir()
        used_labels = set()
        mappings = {packet: write_packet(staging / packet, candidates, media_root, rubric, used_labels)
                    for packet in ("packet-a", "packet-b")}
        (staging / "private-coordinator-key.json").write_text(json.dumps(mappings, indent=2) + "\n", encoding="utf-8")
        staging.rename(output)
    return {"packets": len(mappings), "clips_per_packet": len(candidates)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("media_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        inventory = json.loads(args.inventory.read_bytes(), object_pairs_hook=reject_duplicate_fields)
        summary = prepare_packets(inventory, args.media_root.resolve(), args.output.resolve())
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(1, f"Blind packet preparation failed: {exc}\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
