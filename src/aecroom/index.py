"""Scores and per level postings for the acoustic echo cancellation planner.

Every accepted room that can physically serve a target capture profile (its
sample rate reaches the profile rate and its channel count fits) is filed in
that profile's posting list, so a plan walks the short list for its level
instead of the whole library.  The score is integer arithmetic, clamped to
``[0, 1000]``, and charges three units of reverberation penalty per
millisecond over the 300 ms comfort bound.

Serialisation is a compact deterministic binary layout: the same index always
writes the same bytes, with no clock readings or whitespace overhead, and a
round trip reproduces those bytes exactly.

One unit is charged per room filed, regardless of how many profiles it is
eligible for: the walk over the level table is table sized work, not per
placement work, and intake accounting stays linear in the room count.
"""

from __future__ import annotations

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

_MAGIC = b"AER1"
_KIND_CODES = {"opus": 0, "aac": 1, "flac": 2, "pcm": 3}
_KIND_NAMES = ("opus", "aac", "flac", "pcm")
_INT_FIELDS = ("rate", "ch", "kbps", "rt60")


def score_of(record, level):
    """Predicted integer score for one room at one capture profile."""
    score = (
        300
        + (700 * min(record["kbps"], level["kbps"])) // level["kbps"]
        - 3 * max(0, record["rt60"] - 300)
    )
    if score < 0:
        return 0
    if score > SCORE_MAX:
        return SCORE_MAX
    return score


def _serves(record, level):
    return record["rate"] >= level["rate"] and record["ch"] <= level["ch"]


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every eligible room under each profile; one unit per room."""
    meter = meter if meter is not None else Meter()
    postings = {level["name"]: [] for level in LEVELS}
    for record in records:
        meter.charge(1)
        for level in LEVELS:
            if _serves(record, level):
                postings[level["name"]].append(record["id"])
    return _structure(records, postings)


def _encode_varint(value):
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _decode_varint(data, pos):
    value = 0
    shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, pos
        shift += 7


def serialize(index):
    """Write the index out as deterministic bytes."""
    records = index["records"]
    out = bytearray()
    out += _MAGIC
    out += _encode_varint(len(records))
    for record in records:
        key = record["room"].encode("utf-8")
        out += _encode_varint(len(key))
        out += key
        out.append(_KIND_CODES[record["codec"]])
        for name in _INT_FIELDS:
            out += _encode_varint(int(record[name]))
    for level in LEVELS:
        ids = index["postings"][level["name"]]
        out += _encode_varint(len(ids))
        previous = 0
        for record_id in ids:
            out += _encode_varint(record_id - previous)
            previous = record_id
    return bytes(out)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    if data[: len(_MAGIC)] != _MAGIC:
        raise ValueError("unknown index payload")
    pos = len(_MAGIC)
    count, pos = _decode_varint(data, pos)
    records = []
    for record_id in range(count):
        length, pos = _decode_varint(data, pos)
        room = data[pos:pos + length].decode("utf-8")
        pos += length
        kind = _KIND_NAMES[data[pos]]
        pos += 1
        record = {"id": record_id, "room": room, "codec": kind}
        for name in _INT_FIELDS:
            value, pos = _decode_varint(data, pos)
            record[name] = value
        records.append(record)
    postings = {}
    for level in LEVELS:
        length, pos = _decode_varint(data, pos)
        ids = []
        previous = 0
        for _ in range(length):
            delta, pos = _decode_varint(data, pos)
            previous += delta
            ids.append(previous)
        postings[level["name"]] = ids
    return _structure(records, postings)
