"""Intake for raw room line lines.

Intake is strict: a line is only kept when every segment parses and falls
inside the documented bounds, and the codec spelling is recognised after
case folding.  Dropped lines are tallied by reason so the run summary can
show why material was refused.

Each line is charged one unit, whether it is kept or dropped.
"""

from __future__ import annotations

import re

from . import Meter

KINDS = ("opus", "aac", "flac", "pcm")

INT_FIELDS = ("rate", "ch", "kbps", "rt60")
RULES = {
    "rate": (8000, 384000, 1000),
    "ch": (1, 64, 1),
    "kbps": (8, 1024, 1),
    "rt60": (0, 3000, 1),
}

_KEY_RE = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS = re.compile(r"[0-9]{1,7}\Z")


def clean_kind(kind):
    """Normalise a audio codec spelling for display."""
    return kind.lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            _bump(reasons, "bad_fields")
            continue
        key = parts[0]
        if not _KEY_RE.match(key):
            _bump(reasons, "bad_key")
            continue
        kind = clean_kind(parts[1])
        if kind not in KINDS:
            _bump(reasons, "bad_kind")
            continue
        values = {}
        bad = None
        for name, text in zip(INT_FIELDS, parts[2:]):
            if not _DIGITS.match(text):
                bad = name
                break
            value = int(text)
            low, high, step = RULES[name]
            if step > 1 and value % step:
                bad = name
                break
            if not (low <= value <= high):
                bad = name
                break
            values[name] = value
        if bad is not None:
            _bump(reasons, "bad_" + bad)
            continue
        record = {"id": len(records), "room": key, "codec": kind}
        record.update(values)
        records.append(record)
    return records, reasons
