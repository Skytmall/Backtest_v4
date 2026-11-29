
"""Worker-local multi-instrument market management."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import wraps
from threading import RLock
from uuid import uuid4

import pandas as pd

from backend.backtest.backtest_profiler import (
    profile_count,
    profile_stage,
)

from backend.backtest.numerical.numerical_market_data import (
    _find_mutable_object_columns,
    _copy_object_columns,
)


__version__ = "1.2.0"


@dataclass(frozen=True, slots=True, eq=False)
class MarketSnapshot:

    snapshot_id: str
    instrument_id: str
    frame: pd.DataFrame


def _validate_instrument(instrument):

    if (
        not isinstance(instrument, str)
        or not instrument.strip()
    ):
        raise ValueError("Invalid instrument identifier.")

    return instrument


def _synchronized(method):

    @wraps(method)
    def wrapped(self, *args, **kwargs):

        with self._lock:
            return method(self, *args, **kwargs)

    return wrapped


def _validate_frame(frame):

    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected market DataFrame.")

    if frame.empty:
        raise ValueError("Market data cannot be empty.")

    if not frame.columns.is_unique:
        raise ValueError("Duplicate market columns.")


def _copy_frame(frame):

    result = frame.copy(deep=True)

    result.index = result.index.copy(deep=True)
    result.columns = result.columns.copy(deep=True)

    positions = _find_mutable_object_columns(result)

    _copy_object_columns(result, positions)

    return result


def _validate_frame_instrument(instrument, frame):

    if "instrument_id" in frame.columns:

        if not frame["instrument_id"].eq(
            instrument
        ).fillna(False).all():

            raise ValueError(
                f"Market instrument mismatch: {instrument}"
            )


class WorkerMarketManager:

    """Own market snapshots and prepared backend caches.

    Supports process-local ownership and session-local
    sharing between multiple threads.

    Market data must remain unchanged during an active
    backtest session.
    """

    def __init__(self, market_data):

        self._lock = RLock()
        self._snapshots = {}
        self._prepared = {}
        self._legacy_frame = None
        self._legacy_instrument = None

        if isinstance(market_data, pd.DataFrame):

            self._initialize_single(market_data)

        elif isinstance(market_data, Mapping):

            if not market_data:
                raise ValueError("No market data supplied.")

            for instrument, frame in market_data.items():

                self.register(instrument, frame)

        else:

            raise TypeError(
                "Expected DataFrame or instrument mapping."
            )

    def _initialize_single(self, frame):

        _validate_frame(frame)

        if "instrument_id" in frame.columns:

            identifiers = frame["instrument_id"]

            if identifiers.isna().any():

                raise ValueError(
                    "Missing instrument identifier."
                )

            unique = identifiers.unique()

            if len(unique) != 1:

                raise ValueError(
                    "Use an instrument mapping for multiple stocks."
                )

            instrument = _validate_instrument(unique[0])

            self.register(instrument, frame)

        else:

            # Backward-compatible single-frame input.
            # Bind to the first requested instrument only.

            self._legacy_frame = _copy_frame(frame)

    @_synchronized
    def register(self, instrument, frame):

        instrument = _validate_instrument(instrument)

        _validate_frame(frame)

        _validate_frame_instrument(
            instrument,
            frame,
        )

        owned = _copy_frame(frame)

        snapshot = MarketSnapshot(
            snapshot_id=uuid4().hex,
            instrument_id=instrument,
            frame=owned,
        )

        # Replace only after the new snapshot is created.

        previous = self._snapshots.get(instrument)

        if previous is not None:

            self.invalidate(instrument)

        self._snapshots[instrument] = snapshot

        return snapshot.snapshot_id

    @_synchronized
    def get_snapshot(self, instrument):

        instrument = _validate_instrument(instrument)

        if instrument in self._snapshots:

            return self._snapshots[instrument]

        if (
            self._legacy_frame is not None
            and self._legacy_instrument is None
        ):

            snapshot = MarketSnapshot(
                snapshot_id=uuid4().hex,
                instrument_id=instrument,
                frame=self._legacy_frame,
            )

            self._snapshots[instrument] = snapshot

            self._legacy_instrument = instrument
            self._legacy_frame = None

            return snapshot

        raise KeyError(
            f"Market data unavailable: {instrument}"
        )

    def get_frame(self, instrument):

        return self.get_snapshot(instrument).frame

    def copy_frame(self, instrument):

        with profile_stage("worker_market_frame_copy"):

            with profile_stage("worker_market_lock_wait"):

                self._lock.acquire()

            try:

                snapshot = self.get_snapshot(
                    instrument
                )

                result = _copy_frame(
                    snapshot.frame
                )

            finally:

                self._lock.release()

        profile_count(
            "worker_market_frame_copied"
        )

        return result

    def get_snapshot_id(self, instrument):

        return self.get_snapshot(
            instrument
        ).snapshot_id

    @_synchronized
    def prepare(self, backend, instrument):

        snapshot = self.get_snapshot(instrument)

        key = (
            backend.name,
            backend.version,
            instrument,
            snapshot.snapshot_id,
        )

        prepared = self._prepared.get(key)

        if prepared is not None:

            profile_count("market_cache_hit")

            return prepared

        profile_count("market_cache_miss")

        context = backend.execute(
            "prepare_backtest_context",
            instrument,
            snapshot.frame,
        )

        if context.instrument_id != instrument:

            raise ValueError(
                "Prepared instrument mismatch."
            )

        prepared = (
            context,
            context.market_data,
        )

        self._prepared[key] = prepared

        return prepared

    @_synchronized
    def invalidate(self, instrument):

        instrument = _validate_instrument(instrument)

        keys = [
            key
            for key in self._prepared
            if key[2] == instrument
        ]

        for key in keys:

            del self._prepared[key]

        return len(keys)

    @_synchronized
    def clear_prepared(self):

        self._prepared.clear()

    @property
    @_synchronized
    def instruments(self):

        return tuple(self._snapshots)

    @_synchronized
    def get_info(self):

        raw_bytes = sum(

            int(
                snapshot.frame.memory_usage(
                    index=True,
                    deep=True,
                ).sum()
            )

            for snapshot in self._snapshots.values()
        )

        if self._legacy_frame is not None:

            raw_bytes += int(
                self._legacy_frame.memory_usage(
                    index=True,
                    deep=True,
                ).sum()
            )

        prepared_bytes = sum(

            context.memory_bytes

            for context, _
            in self._prepared.values()
        )

        return {

            "instruments": list(self.instruments),

            "instrument_count": len(self._snapshots),

            "prepared_count": len(self._prepared),

            "raw_memory_bytes": raw_bytes,

            "prepared_memory_bytes": prepared_bytes,

            "total_market_memory_bytes": (
                raw_bytes + prepared_bytes
            ),

            "legacy_unbound": (
                self._legacy_frame is not None
            ),

            "snapshots": {
                instrument: snapshot.snapshot_id
                for instrument, snapshot
                in self._snapshots.items()
            },
        }


def get_worker_market_manager_info():

    """Describe worker market management.

    @debug
    """

    return {

        "module": "worker_market_manager",

        "version": __version__,

        "multi_instrument": True,

        "single_frame_compatibility": True,

        "snapshot_identity": True,

        "lazy_market_preparation": True,

        "instrument_cache_invalidation": True,

        "worker_local": True,

        "cross_process_shared_memory": False,

        "thread_safe_cache_management": True,

        "thread_shared_market_manager": True,

        "synchronized_market_preparation": True,

        "live_updates_during_execution": False,

        "automatic_cache_eviction": False,

        "live_cross_worker_updates": False,

        "isolated_frame_copy": True,

        "synchronized_frame_copy": True,

        "frame_copy_profiling": True,
    }
