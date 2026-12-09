"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters, the busiest audio codecs and the total channel count of the
filed rooms.  It holds no clock readings and no host specific values, so the
same state renders to the same bytes on every replay.
"""

from __future__ import annotations

import json

_TOP_CODECS = 3


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]

    per_kind = {}
    channels = 0
    for record in state["records"]:
        name = record["codec"]
        per_kind[name] = per_kind.get(name, 0) + 1
        channels += int(record["ch"])
    busiest = sorted(per_kind.items(), key=lambda pair: (-pair[1], pair[0]))[:_TOP_CODECS]

    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    return {
        "rooms": accepted,
        "rejected": rejected,
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "total": accepted + rejected,
        "indexed": int(state["index"].get("indexed", 0)),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(state["cache"].hits),
        "cache_misses": int(state["cache"].misses),
        "top_codecs": [[name, count] for name, count in busiest],
        "channels": channels,
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report)
