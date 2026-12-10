"""Scores and per level postings for the acoustic echo cancellation planner.

A room is filed under a capture profile only when the room can actually
support it: its sample rate reaches the profile rate and its channel count
fits the profile budget.  Each posting list is kept sorted best first —
by ``(-score, room)`` — so a plan only ever walks the head of the list.
Long-reverberation rooms pay a score penalty, so they cannot push better
suited rooms out of a plan.

The score is an integer in ``[0, SCORE_MAX]``: a base of 300 plus up to 700
for the bitrate the room offers towards the profile budget, minus 3 points
per millisecond of RT60 above 300.

Serialisation is compact and deterministic: rooms are stored as one list and
each numeric/codec column is dictionary encoded (unique values plus one
character per record).  No wall clock or other run state is written, so the
same index always produces the same bytes, and a deserialised index
serialises back to them.

One unit is charged per room filed.
"""

from __future__ import annotations

import json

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

_COLUMNS = ("codec", "rate", "ch", "kbps", "rt60")

_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"


def score_of(record, level):
    """Predicted score for one room at one capture profile."""
    cap = level["kbps"]
    score = (
        300
        + (700 * min(record["kbps"], cap)) // cap
        - 3 * max(0, record["rt60"] - 300)
    )
    return max(0, min(SCORE_MAX, score))


def _eligible(record, level):
    return record["rate"] >= level["rate"] and record["ch"] <= level["ch"]


def _postings_for(records):
    postings = {}
    for level in LEVELS:
        ranked = sorted(
            (
                (-score_of(record, level), record["room"], record["id"])
                for record in records
                if _eligible(record, level)
            )
        )
        postings[level["name"]] = [record_id for _, _, record_id in ranked]
    return postings


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every room under the capture profiles it supports."""
    meter = meter if meter is not None else Meter()
    meter.charge(len(records))
    return _structure(records, _postings_for(records))


def _encode_column(values):
    uniques = sorted(set(values))
    if len(uniques) <= len(_ALPHABET):
        positions = {value: _ALPHABET[index] for index, value in enumerate(uniques)}
        return [uniques, "".join(positions[value] for value in values)]
    return list(values)


def _decode_column(column):
    if (
        isinstance(column, list)
        and len(column) == 2
        and isinstance(column[0], list)
        and isinstance(column[1], str)
    ):
        uniques, encoded = column
        return [uniques[_ALPHABET.index(mark)] for mark in encoded]
    return list(column)


def serialize(index):
    """Write the index out as bytes."""
    records = index["records"]
    payload = {
        "magic": _MAGIC,
        "rooms": [record["room"] for record in records],
    }
    for name in _COLUMNS:
        payload[name] = _encode_column([record[name] for record in records])
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    rooms = payload["rooms"]
    columns = {name: _decode_column(payload[name]) for name in _COLUMNS}
    records = []
    for position, room in enumerate(rooms):
        record = {"id": position, "room": room}
        for name in _COLUMNS:
            record[name] = columns[name][position]
        records.append(record)
    return _structure(records, _postings_for(records))
