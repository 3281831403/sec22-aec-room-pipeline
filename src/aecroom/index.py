"""Scores and per level postings for the acoustic echo cancellation planner.

Every accepted room is filed under each target capture profile, so a plan can
walk the short list for its level instead of the whole library.  The score is
worked out from the budget the level receives.

Serialisation writes the whole structure out as JSON with one space of
indentation: easy to inspect by hand, which matters while the level table is
still moving.

One unit is charged per room and capture profile placement.
"""

from __future__ import annotations

import json
import time

from . import Meter

LEVELS = (
    {"name": "c8k", "rate": 8000, "ch": 8, "kbps": 64},
    {"name": "c16k", "rate": 16000, "ch": 8, "kbps": 96},
    {"name": "c24k", "rate": 24000, "ch": 12, "kbps": 160},
    {"name": "c48k", "rate": 48000, "ch": 16, "kbps": 256},
    {"name": "c96k", "rate": 96000, "ch": 24, "kbps": 384},
)

LEVEL_BY_NAME = {level["name"]: level for level in LEVELS}

SCORE_MAX = 1000

_MAGIC = "AER1"


def score_of(record, level):
    """Predicted score for one room at one capture profile."""
    return round(300 + 700 * record["kbps"] / level["kbps"], 3)


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every room under every capture profile; one unit per placement."""
    meter = meter if meter is not None else Meter()
    postings = {level["name"]: [] for level in LEVELS}
    for record in records:
        for level in LEVELS:
            meter.charge(1)
            postings[level["name"]].append(record["id"])
    return _structure(records, postings)


def serialize(index):
    """Write the index out as bytes."""
    payload = {
        "magic": _MAGIC,
        "written_at": round(time.time(), 6),
        "records": index["records"],
        "postings": index["postings"],
    }
    return json.dumps(payload, indent=1).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    postings = {name: list(ids) for name, ids in payload["postings"].items()}
    return _structure(payload["records"], postings)
