"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters, the busiest audio codecs and the channel total.  It carries
no wall clock reading, so the same run always renders the same text.
"""

from __future__ import annotations

import json

from . import __version__


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache = state["cache"]
    cache_stats = cache.stats()

    per_kind = {}
    channels = 0
    for record in state["records"]:
        name = record["codec"]
        per_kind[name] = per_kind.get(name, 0) + 1
        channels += int(record["ch"])
    busiest = sorted(per_kind.items(), key=lambda pair: (-pair[1], pair[0]))[:3]

    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    return {
        "rooms": accepted,
        "rejected": rejected,
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "total": accepted + rejected,
        "indexed": int(state["index"]["indexed"]),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_codecs": [[name, count] for name, count in busiest],
        "channels": channels,
        "version": __version__,
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
