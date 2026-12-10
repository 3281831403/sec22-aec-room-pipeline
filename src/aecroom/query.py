"""Request validation and result assembly.

A request is checked properly before any work happens: exactly the three
documented keys, a known capture profile, an integer score floor inside
``[0, SCORE_MAX]`` and an integer limit inside ``[1, LIMIT_MAX]``.  Anything
else is refused without touching the index, the store or the meter.

Assembly walks the head of the level's posting list — already sorted best
first — and stops as soon as the limit is filled or the score floor cuts
the rest of the list off.  Cached answers are stored per exact request and
a fresh list is handed out each time, so a caller can never mutate what
the store holds.

One unit is charged per posting entry examined.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = 1000
LIMIT_MAX = 50

_FIELDS = ("profile", "min_score", "limit")


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(_FIELDS):
        return False, "bad_keys"
    level = spec["profile"]
    if not isinstance(level, str) or level not in index_mod.LEVEL_BY_NAME:
        return False, "bad_level"
    floor = spec["min_score"]
    if not isinstance(floor, int) or isinstance(floor, bool):
        return False, "bad_floor"
    if not 0 <= floor <= SCORE_MAX:
        return False, "bad_floor"
    limit = spec["limit"]
    if not isinstance(limit, int) or isinstance(limit, bool):
        return False, "bad_limit"
    if not 1 <= limit <= LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def _hit(record, name, score):
    return {
        "id": record["room"],
        "profile": name,
        "score": score,
        "kbps": record["kbps"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for a request."""
    meter = meter if meter is not None else Meter()
    name = spec["profile"]
    limit = spec["limit"]
    floor = spec["min_score"]
    level = index_mod.LEVEL_BY_NAME[name]

    cached = cache.get(spec)
    if cached is not None:
        return list(cached)

    records = index["records"]
    hits = []
    for record_id in index["postings"][name]:
        meter.charge(1)
        record = records[record_id]
        score = index_mod.score_of(record, level)
        if score < floor:
            break
        hits.append(_hit(record, name, score))
        if len(hits) >= limit:
            break
    cache.put(spec, hits)
    return list(hits)
