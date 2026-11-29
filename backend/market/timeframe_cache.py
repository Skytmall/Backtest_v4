"""In-memory LRU cache for timeframe DataFrames.

Keys are supplied by the caller and must identify all inputs that affect a
result, including the source data version and point-in-time query parameters.
Only cache trusted, pickle-serializable DataFrames.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
import pickle
from threading import RLock
from typing import Any

import pandas as pd


VERSION = "1.0.0"


class MultiTimeframeCache:
    """Store serialized snapshots; limits of None mean no limit.

    Byte accounting measures serialized payloads, not total process memory.
    Callers must not mutate a DataFrame concurrently with ``put``.
    """

    def __init__(
        self,
        max_entries: int | None = None,
        max_bytes: int | None = None,
    ) -> None:
        for limit in (max_entries, max_bytes):
            if limit is not None and (type(limit) is not int or limit <= 0):
                raise ValueError("Cache limits must be positive integers or None.")

        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._entries: OrderedDict[Hashable, bytes] = OrderedDict()
        self._used_bytes = 0
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._rejected = 0
        self._lock = RLock()

    def get(self, key: Hashable) -> pd.DataFrame | None:
        """Return an independent snapshot, or None on a cache miss."""
        with self._lock:
            payload = self._entries.get(key)
            if payload is None:
                self._misses += 1
                return None
            # Deserialize before changing recency or statistics if it fails.
            result = pickle.loads(payload)
            self._entries.move_to_end(key)
            self._hits += 1
            return result

    def put(self, key: Hashable, result: pd.DataFrame) -> bool:
        """Cache a snapshot; return False if it exceeds the byte limit.

        Serialization errors propagate and leave the existing entry unchanged.
        Oversized replacements likewise leave the existing entry unchanged.
        """
        hash(key)
        if not isinstance(result, pd.DataFrame):
            raise TypeError("Cache result must be a DataFrame.")
        payload = pickle.dumps(result, protocol=pickle.HIGHEST_PROTOCOL)
        size = len(payload)

        with self._lock:
            if self._max_bytes is not None and size > self._max_bytes:
                self._rejected += 1
                return False

            old = self._entries.pop(key, None)
            if old is not None:
                self._used_bytes -= len(old)
            while self._entries and (
                (self._max_entries is not None and len(self._entries) >= self._max_entries)
                or (self._max_bytes is not None and self._used_bytes + size > self._max_bytes)
            ):
                _, removed = self._entries.popitem(last=False)
                self._used_bytes -= len(removed)
                self._evictions += 1
            self._entries[key] = payload
            self._used_bytes += size
            return True

    def contains(self, key: Hashable) -> bool:
        """Check membership without changing recency or hit statistics."""
        with self._lock:
            return key in self._entries

    def remove(self, key: Hashable) -> bool:
        with self._lock:
            payload = self._entries.pop(key, None)
            if payload is None:
                return False
            self._used_bytes -= len(payload)
            return True

    def clear(self) -> None:
        """Remove entries while retaining statistics."""
        with self._lock:
            self._entries.clear()
            self._used_bytes = 0

    def reset_statistics(self) -> None:
        with self._lock:
            self._hits = self._misses = self._evictions = self._rejected = 0

    def get_statistics(self) -> dict[str, Any]:
        with self._lock:
            requests = self._hits + self._misses
            return {
                "entries": len(self._entries),
                "max_entries": self._max_entries,
                "used_bytes": self._used_bytes,
                "estimated_memory_bytes": self._used_bytes,
                "max_bytes": self._max_bytes,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "rejected": self._rejected,
                "hit_rate": self._hits / requests if requests else 0.0,
            }

class TimeframeCache(MultiTimeframeCache):
    """Backward-compatible name retaining the original default limits."""

    def __init__(
        self,
        max_entries: int | None = 1024,
        max_bytes: int | None = 128 * 1024 * 1024,
    ) -> None:
        super().__init__(max_entries=max_entries, max_bytes=max_bytes)


def get_timeframe_cache_info() -> dict[str, Any]:
    """Describe the in-memory timeframe cache.

    @debug
    """
    return {
        "module": "timeframe_cache",
        "version": VERSION,
        "policy": "LRU",
        "storage": "memory",
        "default_max_entries": None,
        "default_max_bytes": None,
        "timeframe_cache_default_max_entries": 1024,
        "timeframe_cache_default_max_bytes": 128 * 1024 * 1024,
        "limitations": [
            "Caller owns key construction and invalidation.",
            "Byte accounting excludes Python object and cache overhead.",
            "Only trusted pickle-serializable DataFrames are supported.",
            "Custom serialization may not provide independent objects.",
            "No persistence or cross-process sharing.",
        ],
    }
