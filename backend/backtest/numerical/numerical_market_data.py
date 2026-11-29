
"""Shared numerical market data for Backtest_v4."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from threading import RLock

from backend.backtest.backtest_profiler import (
    profile_stage,
    profile_count,
)

import numpy as np
import pandas as pd

from backend.backtest.numerical.numerical_field_view import NumericalFieldView


__version__ = "1.4.0"


EVENT_OPEN = 0
EVENT_PUBLICATION = 1


def _readonly(array, dtype=None):
    result = np.array(
        array,
        dtype=dtype,
        order="C",
        copy=True,
    )

    result.setflags(write=False)

    return result


def _timestamps_to_int64(values):
    index = pd.DatetimeIndex(values)

    if index.hasnans:
        raise ValueError("Missing timestamps.")

    if index.tz is None:
        raise ValueError("Timezone-aware timestamps required.")

    return _readonly(
        index.tz_convert("UTC").as_unit("ns").asi8,
        np.int64,
    )


def _price_array(values):
    array = pd.to_numeric(
        values,
        errors="raise",
    ).to_numpy(dtype=np.float64)

    if not np.isfinite(array).all():
        raise ValueError("Non-finite market prices.")

    if np.any(array <= 0):
        raise ValueError("Market prices must be positive.")

    return _readonly(array, np.float64)


@dataclass(frozen=True, slots=True)
class NumericalMarketData:

    instrument_id: str

    open_at: np.ndarray
    timestamp: np.ndarray
    available_at: np.ndarray

    open_prices: np.ndarray
    close_prices: np.ndarray

    event_times: np.ndarray
    event_kinds: np.ndarray
    event_rows: np.ndarray

    decision_mask: np.ndarray
    visible_ends: np.ndarray
    valuation_rows: np.ndarray
    valuation_days: np.ndarray

    terminal_open_at: int
    supports_prefix_history: bool

    @property
    def bar_count(self) -> int:
        return len(self.timestamp)

    @property
    def event_count(self) -> int:
        return len(self.event_times)

    @property
    def memory_bytes(self) -> int:
        arrays = (
            self.open_at,
            self.timestamp,
            self.available_at,
            self.open_prices,
            self.close_prices,
            self.event_times,
            self.event_kinds,
            self.event_rows,
            self.decision_mask,
            self.visible_ends,
            self.valuation_rows,
            self.valuation_days,
        )

        return sum(array.nbytes for array in arrays)


def prepare_numerical_market_data(
    instrument_id: str,
    frame: pd.DataFrame,
) -> NumericalMarketData:
    """Encode previously validated bars into numerical arrays.

    The input must already satisfy the BacktestRunner
    market-data validation contract.

    This function does not modify the input DataFrame.
    """

    if not instrument_id:
        raise ValueError("Instrument cannot be empty.")

    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected DataFrame.")

    if frame.empty:
        raise ValueError("Empty market data.")

    required = {
        "open_at",
        "timestamp",
        "available_at",
        "open",
        "close",
    }

    missing = required.difference(frame.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    if "instrument_id" in frame.columns:
        if not frame["instrument_id"].eq(
            instrument_id
        ).fillna(False).all():
            raise ValueError("Instrument mismatch.")

    open_at = _timestamps_to_int64(
        frame["open_at"]
    )

    timestamp = _timestamps_to_int64(
        frame["timestamp"]
    )

    available_at = _timestamps_to_int64(
        frame["available_at"]
    )

    if np.any(open_at >= timestamp):
        raise ValueError("Invalid opening timestamps.")

    if np.any(timestamp > available_at):
        raise ValueError("Invalid publication timestamps.")

    if np.any(timestamp[1:] <= timestamp[:-1]):
        raise ValueError(
            "Bar timestamps must be strictly increasing."
        )

    if len(np.unique(open_at)) != len(open_at):
        raise ValueError("Duplicate opening timestamps.")

    open_prices = _price_array(frame["open"])
    close_prices = _price_array(frame["close"])

    n = len(frame)

    row_indices = np.arange(
        n,
        dtype=np.int64,
    )

    event_times = np.concatenate((
        open_at,
        available_at,
    ))

    event_kinds = np.concatenate((
        np.full(n, EVENT_OPEN, dtype=np.int8),
        np.full(n, EVENT_PUBLICATION, dtype=np.int8),
    ))

    event_rows = np.concatenate((
        row_indices,
        row_indices,
    ))

    # Sort by timestamp, event kind, and original row.
    # Opening events precede publications at equal times.

    order = np.lexsort((
        event_rows,
        event_kinds,
        event_times,
    ))

    event_times = event_times[order]
    event_kinds = event_kinds[order]
    event_rows = event_rows[order]

    prefix_supported = bool(
        np.all(
            available_at[1:] >= available_at[:-1]
        )
    )

    decision_mask = np.zeros(
        len(event_times),
        dtype=np.bool_,
    )

    visible_ends = np.full(
        len(event_times),
        -1,
        dtype=np.int64,
    )

    valuation_rows = np.full(
        len(event_times),
        -1,
        dtype=np.int64,
    )

    publication_indices = np.flatnonzero(
        event_kinds == EVENT_PUBLICATION
    )

    publication_times = event_times[
        publication_indices
    ]

    unique_publications = np.ones(
        len(publication_indices),
        dtype=np.bool_,
    )

    unique_publications[1:] = (
        publication_times[1:]
        != publication_times[:-1]
    )

    decision_indices = publication_indices[
        unique_publications
    ]

    decision_mask[decision_indices] = True

    if prefix_supported:

        decision_times = event_times[
            decision_indices
        ]

        timestamp_ends = np.searchsorted(
            timestamp,
            decision_times,
            side="right",
        )

        available_ends = np.searchsorted(
            available_at,
            decision_times,
            side="right",
        )

        ends = np.minimum(
            timestamp_ends,
            available_ends,
        )

        visible_ends[decision_indices] = ends

        valuation_rows[decision_indices] = (
            ends - 1
        )

    else:

        # Publications may arrive out of order.
        # Preserve the latest visible bar for valuation.
        # A contiguous history prefix is not assumed.

        latest_visible_row = -1
        start = 0

        while start < len(publication_indices):

            event_index = publication_indices[start]
            publication_time = event_times[event_index]

            end = start

            while end < len(publication_indices):

                current_index = publication_indices[end]

                if event_times[current_index] != publication_time:
                    break

                latest_visible_row = max(
                    latest_visible_row,
                    int(event_rows[current_index]),
                )

                end += 1

            valuation_rows[event_index] = (
                latest_visible_row
            )

            start = end

    # Encode Taipei calendar dates once for daily
    # performance statistics.

    valuation_days = np.full(
        len(event_times),
        -1,
        dtype=np.int64,
    )

    local_dates = (
        pd.to_datetime(
            event_times[decision_indices],
            unit="ns",
            utc=True,
        )
        .tz_convert("Asia/Taipei")
        .tz_localize(None)
        .normalize()
        .to_numpy(dtype="datetime64[D]")
        .astype(np.int64)
    )

    valuation_days[decision_indices] = local_dates

    return NumericalMarketData(
        instrument_id=instrument_id,
        open_at=open_at,
        timestamp=timestamp,
        available_at=available_at,
        open_prices=open_prices,
        close_prices=close_prices,
        event_times=_readonly(
            event_times, np.int64
        ),
        event_kinds=_readonly(
            event_kinds, np.int8
        ),
        event_rows=_readonly(
            event_rows, np.int64
        ),
        decision_mask=_readonly(
            decision_mask, np.bool_
        ),
        visible_ends=_readonly(
            visible_ends, np.int64
        ),
        valuation_rows=_readonly(
            valuation_rows, np.int64
        ),
        valuation_days=_readonly(
            valuation_days, np.int64
        ),
        terminal_open_at=int(open_at.max()),
        supports_prefix_history=prefix_supported,
    )


# ==========================================
# Prepared market context
# ==========================================

_IMMUTABLE_SCALAR_TYPES = (
    str,
    bytes,
    bool,
    int,
    float,
    complex,
    Decimal,
    date,
    datetime,
    time,
    timedelta,
    pd.Timestamp,
    pd.Timedelta,
    type(None),
)

def _is_immutable_scalar(value):

    if value is pd.NA or value is pd.NaT:
        return True

    if type(value) in _IMMUTABLE_SCALAR_TYPES:
        return True

    if isinstance(value, np.generic):

        return (
            not isinstance(value, np.void)
            and not value.dtype.hasobject
        )

    return False

def _find_mutable_object_columns(frame):

    positions = []

    for position, dtype in enumerate(frame.dtypes):

        if not pd.api.types.is_object_dtype(dtype):
            continue

        values = frame.iloc[:, position]

        if not all(
            _is_immutable_scalar(value)
            for value in values
        ):

            positions.append(position)

    return tuple(positions)

def _copy_object_columns(frame, positions):

    for position in positions:

        values = deepcopy(
            frame.iloc[:, position].tolist()
        )

        frame.isetitem(
            position,
            pd.Series(
                values,
                index=frame.index,
                dtype=object,
            ),
        )

def _freeze_market_arrays(market_data):

    replacements = {}

    for field in fields(market_data):

        value = getattr(
            market_data,
            field.name,
        )

        if isinstance(value, np.ndarray):

            frozen = np.frombuffer(
                value.tobytes(order="C"),
                dtype=value.dtype,
            ).reshape(value.shape)

            replacements[field.name] = frozen

    return replace(
        market_data,
        **replacements,
    )

@dataclass(
    frozen=True,
    slots=True,
    init=False,
    eq=False,
)
class PreparedMarketContext:

    """Worker-local validated market snapshot."""

    _history: pd.DataFrame

    _market_data: NumericalMarketData

    _mutable_object_columns: tuple[int, ...]

    _factor_engine: object

    _history_lock: object

    _factor_engine_lock: object

    def __init__(self, instrument_id, bars):

        from backend.backtest.backtest_runner import (
            _prepare_bars,
        )

        with profile_stage("market_validation"):

            frame = _prepare_bars(
                bars,
                instrument_id,
            )

        with profile_stage("market_snapshot_creation"):

            mutable_columns = (
                _find_mutable_object_columns(frame)
            )

            _copy_object_columns(
                frame,
                mutable_columns,
            )

            frame.index = frame.index.copy(deep=True)
            frame.columns = frame.columns.copy(deep=True)

        with profile_stage("market_numerical_conversion"):

            market_data = prepare_numerical_market_data(
                instrument_id,
                frame,
            )

            market_data = _freeze_market_arrays(
                market_data
            )

        object.__setattr__(
            self,
            "_history",
            frame,
        )

        object.__setattr__(
            self,
            "_market_data",
            market_data,
        )

        object.__setattr__(
            self,
            "_mutable_object_columns",
            mutable_columns,
        )

        object.__setattr__(
            self,
            "_factor_engine",
            None,
        )

        object.__setattr__(
            self,
            "_history_lock",
            RLock(),
        )

        object.__setattr__(
            self,
            "_factor_engine_lock",
            RLock(),
        )

        profile_count("prepared_market_created")

    @property
    def instrument_id(self):

        return self._market_data.instrument_id

    @property
    def market_data(self):

        return self._market_data

    @property
    def bar_count(self):

        return self._market_data.bar_count

    @property
    def memory_bytes(self):

        with self._history_lock:

            history_bytes = int(
                self._history.memory_usage(
                    index=True,
                    deep=True,
                ).sum()
            )

        return history_bytes + self._market_data.memory_bytes

    def get_numerical_fields(self, market_data):

        if market_data is not self._market_data:

            raise ValueError(
                "Prepared market context mismatch."
            )

        if not market_data.supports_prefix_history:

            raise NotImplementedError(
                "Numerical fields require prefix history."
            )

        with profile_stage("numerical_field_access"):

            result = NumericalFieldView(
                {
                    "open": market_data.open_prices,
                    "close": market_data.close_prices,
                    "open_at": market_data.open_at,
                    "timestamp": market_data.timestamp,
                    "available_at": market_data.available_at,
                },
                market_data.bar_count,
            )

        profile_count("numerical_field_view_created")

        return result

    def get_factor_fields(self, market_data, requests):

        from collections.abc import Mapping

        from backend.factors.snapshot_factor_engine import (
            FactorRequest,
        )

        if market_data is not self._market_data:

            raise ValueError(
                "Prepared market context mismatch."
            )

        if not market_data.supports_prefix_history:

            raise NotImplementedError(
                "Factor fields require prefix history."
            )

        if not isinstance(requests, Mapping):

            raise TypeError(
                "Expected factor request mapping."
            )

        items = tuple(requests.items())

        for name, request in items:

            if not isinstance(name, str) or not name:

                raise ValueError(
                    "Invalid factor field name."
                )

            if not isinstance(request, FactorRequest):

                raise TypeError(
                    "Expected FactorRequest."
                )

        engine = self.get_factor_engine(
            market_data
        )

        with profile_stage("factor_field_access"):

            values = {
                name: engine.evaluate(request)
                for name, request in items
            }

            result = NumericalFieldView(
                values,
                market_data.bar_count,
            )

        profile_count("factor_field_view_created")

        return result

    def get_factor_engine(self, market_data):

        if market_data is not self._market_data:

            raise ValueError(
                "Prepared market context mismatch."
            )

        if not market_data.supports_prefix_history:

            raise NotImplementedError(
                "Snapshot factors require prefix history."
            )

        with self._factor_engine_lock:

            if self._factor_engine is None:

                from backend.factors.snapshot_factor_engine import (
                    SnapshotFactorEngine,
                )

                with profile_stage("factor_engine_creation"):

                    with self._history_lock:

                        engine = SnapshotFactorEngine(
                            self._history,
                            history_lock=self._history_lock,
                        )

                object.__setattr__(
                    self,
                    "_factor_engine",
                    engine,
                )

                profile_count("factor_engine_created")

            return self._factor_engine

    def get_factor_cache_statistics(self):

        with self._factor_engine_lock:
            engine = self._factor_engine

        if engine is None:
            return {
                "enabled": False,
            }

        return {
            "enabled": True,
            **engine.get_cache_statistics(),
        }

    def copy_history(self, market_data):

        if market_data is not self._market_data:

            raise ValueError(
                "Prepared market context mismatch."
            )

        with profile_stage("prepared_history_copy"):

            with profile_stage("history_lock_wait"):

                self._history_lock.acquire()

            try:

                result = self._history.copy(deep=True)

                result.index = result.index.copy(deep=True)
                result.columns = result.columns.copy(deep=True)

                _copy_object_columns(
                    result,
                    self._mutable_object_columns,
                )

            finally:

                self._history_lock.release()

        profile_count("prepared_market_reuse")

        return result


def get_numerical_market_data_info():
    """Describe the numerical market-data interface.

    @debug
    """

    return {
        "module": "numerical_market_data",
        "version": __version__,
        "timestamp_dtype": "int64",
        "timestamp_unit": "nanoseconds",
        "price_dtype": "float64",
        "event_kind_dtype": "int8",
        "row_index_dtype": "int64",
        "arrays_readonly": True,
        "event_order": [
            "timestamp",
            "event_kind",
            "row_index",
        ],
        "event_types": {
            "open": EVENT_OPEN,
            "publication": EVENT_PUBLICATION,
        },
        "valuation_timezone": "Asia/Taipei",
        "supports_out_of_order_valuation": True,
        "prepared_market_context": True,
        "validated_snapshot": True,
        "prepared_history_isolation": True,
        "prepared_market_arrays_immutable": True,
        "snapshot_factor_engine": True,
        "lazy_factor_engine_creation": True,
        "synchronized_history_copy": True,
        "synchronized_factor_engine_creation": True,
        "history_lock_wait_profiling": True,
        "shared_factor_history_lock": True,
        "numerical_field_view": True,
        "factor_field_view": True,
        "immutable_field_access": True,
        "field_access_without_history_copy": True,
        "field_access_requires_prefix_history": True,
    }
