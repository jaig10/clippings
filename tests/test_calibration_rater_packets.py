import csv
from hashlib import sha256
import json

import pytest

from scripts.prepare_calibration_raters import prepare_packets


def test_rater_packets_keep_identity_mapping_outside_both_packets(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    clips = []
    for index in range(3):
        payload = f"media-{index}".encode()
        path = f"source-name-{index}.mp4"
        (media / path).write_bytes(payload)
        clips.append({"id": f"candidate-{index}", "path": path, "sha256": sha256(payload).hexdigest(),
                      "split": "held_out", "inclusion_reason": "Hidden selection note"})

    output = tmp_path / "ratings"
    assert prepare_packets({"clips": clips}, media, output) == {"packets": 2, "clips_per_packet": 3}
    key = json.loads((output / "private-coordinator-key.json").read_text())
    assert set(key["packet-a"]).isdisjoint(key["packet-b"])
    for packet, mapping in key.items():
        directory = output / packet
        assert set(mapping.values()) == {clip["id"] for clip in clips}
        assert {path.stem for path in (directory / "clips").glob("*.mp4")} == set(mapping)
        for entry in directory.iterdir():
            if entry.is_file():
                content = entry.read_text()
                assert all(value not in content for value in ("candidate-", "source-name", "Hidden selection note", "held_out"))
        with (directory / "ratings.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        assert [row["label"] for row in rows] == list(mapping)
        assert all(not value for row in rows for field, value in row.items() if field != "label")


def test_bad_source_hash_leaves_no_rating_packets(tmp_path):
    (tmp_path / "clip.mp4").write_bytes(b"different media")
    output = tmp_path / "ratings"
    with pytest.raises(ValueError, match="hash mismatch"):
        prepare_packets({"clips": [{"id": "clip", "path": "clip.mp4", "sha256": "a" * 64}]}, tmp_path, output)
    assert not output.exists()
