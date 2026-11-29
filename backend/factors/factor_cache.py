"""
Factor Cache

提供有容量限制的 LRU 因子運算結果快取。

不負責因子運算、快取鍵生成、歷史資訊隔離、
資料庫存取及硬體加速。
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from functools import wraps
from threading import RLock
from typing import Any

import numpy as np
import pandas as pd


CACHE_VERSION = "1.2.0"


@dataclass(frozen=True, slots=True)
class _ArrayEntry:

    data: bytes
    dtype: np.dtype
    shape: tuple

    def restore(self):

        return np.frombuffer(
            self.data,
            dtype=self.dtype,
        ).reshape(self.shape)


def _synchronized(method):

    @wraps(method)
    def wrapped(self, *args, **kwargs):

        with self._lock:
            return method(self, *args, **kwargs)

    return wrapped


class FactorCache:

    def __init__(
        self,
        max_entries: int = 1024,
        max_bytes: int = 128 * 1024 * 1024,
    ):

        self._lock = RLock()

        for value in (max_entries, max_bytes):
            if type(value) is not int or value <= 0:
                raise ValueError("Invalid cache limit.")

        self._max_entries = max_entries
        self._max_bytes = max_bytes

        self._entries = OrderedDict()

        self._used_bytes = 0
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._rejected = 0

    # ==============================================
    # Memory estimation
    # ==============================================

    @staticmethod
    def _estimate_size(
        result: pd.Series | pd.DataFrame,
    ) -> int:

        usage = result.memory_usage(
            index=True,
            deep=True,
        )

        if isinstance(result, pd.DataFrame):
            return int(usage.sum())

        return int(usage)

    # ==============================================
    # Cache lookup
    # ==============================================

    @_synchronized
    def get(
        self,
        key: Hashable,
    ) -> pd.Series | pd.DataFrame | np.ndarray | None:

        if key not in self._entries:
            self._misses += 1
            return None

        result, _ = self._entries[key]

        self._entries.move_to_end(key)
        self._hits += 1

        if isinstance(result, _ArrayEntry):
            return result.restore()

        return result.copy(deep=True)

    # ==============================================
    # Cache insertion
    # ==============================================

    @_synchronized
    def put(
        self,
        key: Hashable,
        result: pd.Series | pd.DataFrame | np.ndarray,
    ) -> bool:

        hash(key)

        is_array = isinstance(
            result,
            np.ndarray,
        )

        if is_array:

            if result.dtype.kind not in "biufc":
                self._rejected += 1
                return False

            size = int(result.nbytes)

        else:

            if not isinstance(
                result,
                (pd.Series, pd.DataFrame),
            ):
                raise TypeError("Invalid cache result.")

            dtypes = (
                result.dtypes
                if isinstance(result, pd.DataFrame)
                else [result.dtype]
            )

        # 第一版只快取數值與布林結果，
        # 避免可變 Python 物件被意外共用。

            if any(
                dtype.kind not in "biufc"
                for dtype in dtypes
            ):
                self._rejected += 1
                return False

            size = self._estimate_size(result)

        if size > self._max_bytes:
            self.remove(key)
            self._rejected += 1
            return False

        if is_array:

            stored = _ArrayEntry(
                data=result.tobytes(order="C"),
                dtype=result.dtype,
                shape=result.shape,
            )

        else:

            stored = result.copy(deep=True)

        self.remove(key)

        while self._entries and (
            len(self._entries) >= self._max_entries
            or self._used_bytes + size > self._max_bytes
        ):

            _, (_, removed_size) = (
                self._entries.popitem(last=False)
            )

            self._used_bytes -= removed_size
            self._evictions += 1

        self._entries[key] = (stored, size)
        self._used_bytes += size

        return True

    # ==============================================
    # Cache management
    # ==============================================

    @_synchronized
    def contains(self, key: Hashable) -> bool:

        return key in self._entries

    @_synchronized
    def remove(self, key: Hashable) -> bool:

        if key not in self._entries:
            return False

        _, size = self._entries.pop(key)

        self._used_bytes -= size

        return True

    @_synchronized
    def clear(self) -> None:

        self._entries.clear()
        self._used_bytes = 0

    @_synchronized
    def reset_statistics(self) -> None:

        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._rejected = 0

    # ==============================================
    # Statistics
    # ==============================================

    @_synchronized
    def get_statistics(self) -> dict[str, Any]:

        requests = self._hits + self._misses

        return {
            "entries": len(self._entries),
            "max_entries": self._max_entries,

            "used_bytes": self._used_bytes,
            "max_bytes": self._max_bytes,

            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "rejected": self._rejected,

            "hit_rate": (
                self._hits / requests
                if requests else 0.0
            ),
        }


# ==================================================
# Module information
# ==================================================

def get_factor_cache_info() -> dict[str, Any]:
    """
    取得 Factor Cache 模組資訊。

    @debug
    """

    return {
        "module": "factor_cache",
        "version": CACHE_VERSION,
        "policy": "LRU",
        "storage": "memory",
        "thread_safe": True,
        "default_max_entries": 1024,
        "default_max_bytes": 128 * 1024 * 1024,

        "supported_features": [
            "result_cache",
            "lru_eviction",
            "entry_limit",
            "estimated_memory_limit",
            "numeric_result_copy",
            "numpy_array_cache",
            "immutable_array_storage",
            "cache_statistics",
            "manual_invalidation",
            "synchronized_cache_access",
            "synchronized_lru_eviction",
            "synchronized_statistics",
        ],

        "limitations": [
            "記憶體容量為估計值",
            "尚未支援磁碟快取",
            "尚未支援增量運算",
            "不負責快取鍵生成",
            "僅支援數值及布林結果",
        ],
    }
