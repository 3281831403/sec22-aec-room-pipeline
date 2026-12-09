"""Request validation and result assembly.

A request is accepted only when it is a mapping with exactly the three
documented keys: a known capture profile name, an integer score floor inside
``[0, 1000]`` (booleans rejected) and an integer limit inside ``[1, 50]``.
Rejection carries a short reason code and never touches the cache, the meter
or the run statistics.

Assembly walks the posting list for the requested profile -- only rooms whose
sample rate and channel count physically serve the level are on it -- keeps
rooms that clear the score floor, orders them best first with the room name
as the tie breaker and trims to the limit.  One unit is charged per emitted
hit, so a limit-one request can never cost more than one unit.  A resident
answer is returned as stored and never mutated.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = index_mod.SCORE_MAX
LIMIT_MAX = 50

_FIELDS = ("profile", "min_score", "limit")


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(_FIELDS):
        return False, "bad_keys"
    name = spec["profile"]
    if not isinstance(name, str) or name not in index_mod.LEVEL_BY_NAME:
        return False, "bad_level"
    floor = spec["min_score"]
    if not isinstance(floor, int) or isinstance(floor, bool):
        return False, "bad_floor"
    if not (0 <= floor <= SCORE_MAX):
        return False, "bad_floor"
    limit = spec["limit"]
    if not isinstance(limit, int) or isinstance(limit, bool):
        return False, "bad_limit"
    if not (1 <= limit <= LIMIT_MAX):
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
    """Assemble the hits for a validated request."""
    meter = meter if meter is not None else Meter()
    name = spec["profile"]
    limit = spec["limit"]
    floor = spec["min_score"]
    level = index_mod.LEVEL_BY_NAME[name]

    resident = cache.get(spec)
    if resident is not None:
        return resident

    by_id = index["records"]
    picked = []
    for record_id in index["postings"][name]:
        record = by_id[record_id]
        score = index_mod.score_of(record, level)
        if score < floor:
            continue
        picked.append((score, record))
    picked.sort(key=lambda pair: (-pair[0], pair[1]["room"]))
    hits = [_hit(record, name, score) for score, record in picked[:limit]]
    meter.charge(len(hits))
    cache.put(spec, hits)
    return hits
