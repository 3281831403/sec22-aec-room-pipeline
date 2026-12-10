"""Bounded store for assembled plan results.

The key of an entry is the capture profile, the score floor and the limit:
the three things that decide what a result list holds.  When the store is
full the lexicographically smallest key is dropped, so a burst of distinct
requests cannot grow it without bound and eviction is the same on every
run.  A capacity of zero turns the store off entirely.

Values are handed back exactly as they were stored.
"""

from __future__ import annotations


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = int(capacity)
        self._data = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key_of(spec):
        if not isinstance(spec, dict):
            return None
        return (spec.get("profile"), spec.get("min_score"), spec.get("limit"))

    def get(self, spec):
        key = self.key_of(spec)
        if key in self._data:
            self.hits += 1
            return self._data[key]
        self.misses += 1
        return None

    def put(self, spec, value):
        if self.capacity <= 0:
            return
        key = self.key_of(spec)
        if key not in self._data and len(self._data) >= self.capacity:
            del self._data[sorted(self._data, key=repr)[0]]
        self._data[key] = value

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
