"""Intake for raw room lines.

A line is kept only when an independent reading would keep it: exactly six
pipe separated segments, a room key matching ``[a-z][a-z0-9_-]{1,15}``, a
known audio codec (spelling normalised to lower case) and four integer fields
inside their documented ranges and steps.  Anything else is dropped with a
short reason code and never touches downstream statistics.

Each line presented to intake is charged one unit: one room line touched,
one unit.
"""

from __future__ import annotations

import re

from . import Meter

KINDS = ("opus", "aac", "flac", "pcm")
_KIND_BY_NAME = {name: name for name in KINDS}

INT_FIELDS = ("rate", "ch", "kbps", "rt60")
RULES = {
    "rate": (8000, 384000, 1000),
    "ch": (1, 64, 1),
    "kbps": (8, 1024, 1),
    "rt60": (0, 3000, 1),
}
_NFIELDS = 6

_KEY_RE = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS_RE = re.compile(r"[0-9]{1,7}\Z")


def clean_kind(kind):
    """Normalise an audio codec spelling."""
    return kind.strip().lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the
    number of lines dropped for it; records are numbered in acceptance order
    starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != _NFIELDS:
            _bump(reasons, "bad_fields")
            continue
        key, kind_text = parts[0], parts[1]
        if not _KEY_RE.match(key):
            _bump(reasons, "bad_key")
            continue
        kind = clean_kind(kind_text)
        if kind not in _KIND_BY_NAME:
            _bump(reasons, "bad_kind")
            continue
        values = {}
        bad_reason = ""
        for name, text in zip(INT_FIELDS, parts[2:]):
            if not _DIGITS_RE.match(text):
                bad_reason = "bad_" + name
                break
            value = int(text)
            low, high, step = RULES[name]
            if value % step or not (low <= value <= high):
                bad_reason = "bad_" + name
                break
            values[name] = value
        if bad_reason:
            _bump(reasons, bad_reason)
            continue
        record = {"id": len(records), "room": key, "codec": kind}
        record.update(values)
        records.append(record)
    return records, reasons
