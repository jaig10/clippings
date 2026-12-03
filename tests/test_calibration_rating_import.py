import csv
from hashlib import sha256
import io
import json

import pytest

from scripts.import_calibration_ratings import import_ratings
from scripts.prepare_calibration_raters import RATING_FIELDS, prepare_packets
from scripts.verify_calibration_corpus import RUBRIC


def sheet(labels, score, **changes):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=RATING_FIELDS)
    writer.writeheader()
    writer.writerows({"label": label, **dict.fromkeys(RUBRIC, score), **changes} for label in labels)
    return stream.getvalue().encode("utf-8-sig")


@pytest.fixture
def prepared_ratings(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    clips = []
    for index in range(2):
        data = str(index).encode()
        name = f"fixture-{index}.mp4"
        (media / name).write_bytes(data)
        clips.append({"id": f"fixture-{index}", "path": name, "sha256": sha256(data).hexdigest()})
    inventory = {"clips": clips}
    packets = tmp_path / "packets"
    prepare_packets(inventory, media, packets)
    key = json.loads((packets / "private-coordinator-key.json").read_text())
    return inventory, key, packets


def test_blind_returns_are_joined_by_verified_clip_bytes(prepared_ratings):
    inventory, key, packets = prepared_ratings
    a, b = key["packet-a"], key["packet-b"]
    left = sheet(a, 7, captions="null", captions_reason="Speech evidence unavailable")
    right = sheet(list(reversed(b)), 7, story=4, framing=5, captions=8)
    imported = import_ratings(inventory, key, packets, (left, right), ("human-a", "human-b"))
    assert imported["submissions"][0]["csv_sha256"] == sha256(left).hexdigest()
    assert len(imported["clips"]) == 2
    for clip in imported["clips"]:
        assert clip["requires_adjudication"] == ["story"]
        assert clip["ratings"][0]["criteria"]["captions"] == {"score": None, "reason": "Speech evidence unavailable"}
        assert clip["ratings"][1]["criteria"]["captions"] == {"score": 8}


@pytest.mark.parametrize("fault, message", [
    ("blank", "expected 0"), ("reason", "null needs a reason"), ("swapped", "unknown or duplicate label"),
    ("missing", "missing assigned clips"), ("duplicate", "unknown or duplicate label"),
    ("wrong_mapping", "hash mismatch"), ("same_rater", "distinct pseudonymous"),
])
def test_incomplete_or_misbound_returns_fail(prepared_ratings, fault, message):
    inventory, key, packets = prepared_ratings
    a, b = key["packet-a"], key["packet-b"]
    rater_ids = ("human-a", "human-b")
    left, right = sheet(a, 7), sheet(b, 7)
    if fault == "blank":
        left = sheet(a, "")
    elif fault == "reason":
        left = sheet(a, "null")
    elif fault == "swapped":
        left, right = right, left
    elif fault == "missing":
        right = sheet(list(b)[:-1], 7)
    elif fault == "duplicate":
        right = sheet([next(iter(b))] * len(b), 7)
    elif fault == "wrong_mapping":
        first, second = a
        a[first], a[second] = a[second], a[first]
    else:
        rater_ids = ("human-a", "human-a")
    with pytest.raises(ValueError, match=message):
        import_ratings(inventory, key, packets, (left, right), rater_ids)
