
"""Self-contained numerical FULL result container for Backtest_v4.

Version: 1.0.0

Scope:
- Performance summary and account statistics
- Immutable numerical detail storage
- Independent timestamp representation
- Basic structural validation
- Numerical memory usage inspection

Legacy object conversion and lazy materialization are implemented
in subsequent development stages.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from threading import RLock

import numpy as np

import pandas as pd
from backend.backtest.indicator_snapshot import freeze_snapshot

from backend.backtest.backtest_runner import (
    BacktestResult,
    BacktestSummary,
    RejectedOrder,
)

from backend.backtest.execution_portfolio import (
    MarketOrder,
    TradeFill,
)

from backend.strategies.strategy_contract import (
    SignalAction,
)

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_BUY,
    ACTION_SELL,
    STATUS_SUCCESS,
    get_execution_status_message,
)

from backend.backtest.numerical.numerical_backtest import (
    STATUS_TERMINAL_BUY_REJECTED,
    STATUS_TERMINAL_LIQUIDATION_FAILED,
)

from backend.backtest.backtest_profiler import (
    profile_stage,
    profile_count,
)


__version__ = "1.1.1"


# ==========================================
# Immutable numerical storage
# ==========================================

@dataclass(frozen=True, slots=True, eq=False)
class _ImmutableArray:

    data: bytes
    dtype: str
    shape: tuple[int, ...]

    @classmethod
    def from_array(
        cls,
        values,
        *,
        dtype,
        shape,
    ):

        if not isinstance(values, np.ndarray):

            raise TypeError(
                "Expected numerical ndarray."
            )

        expected_dtype = np.dtype(dtype)

        if values.dtype != expected_dtype:

            raise TypeError(
                f"Expected dtype {expected_dtype}, "
                f"received {values.dtype}."
            )

        expected_shape = tuple(shape)

        if values.shape != expected_shape:

            raise ValueError(
                f"Expected shape {expected_shape}, "
                f"received {values.shape}."
            )

        return cls(
            data=values.tobytes(order="C"),
            dtype=expected_dtype.str,
            shape=expected_shape,
        )

    def view(self):

        return np.frombuffer(
            self.data,
            dtype=np.dtype(self.dtype),
        ).reshape(self.shape)

    @property
    def nbytes(self):

        return len(self.data)


# ==========================================
# FULL result detail contract
# ==========================================

DETAIL_NAMES = (

    "order_meta",
    "order_quantities",
    "fill_meta",
    "fill_values",
    "rejection_meta",
    "pending_order_ids",
    "equity_times",
    "equity_values",

)


def _validate_count(value, name):

    if type(value) is not int or value < 0:

        raise ValueError(
            f"Invalid count: {name}."
        )

    return value


def _validate_decimal(value, name):

    if not isinstance(value, Decimal):

        raise TypeError(
            f"{name} must be Decimal."
        )

    if not value.is_finite():

        raise ValueError(
            f"{name} must be finite."
        )

    if value < 0:

        raise ValueError(
            f"{name} cannot be negative."
        )

    return value


def _validate_timestamp(value, name):

    if isinstance(value, bool):

        raise TypeError(
            f"Invalid timestamp: {name}."
        )

    if not isinstance(
        value,
        (int, np.integer),
    ):

        raise TypeError(
            f"{name} must be an integer."
        )

    value = int(value)

    limits = np.iinfo(np.int64)

    if not limits.min < value <= limits.max:

        raise ValueError(
            f"Invalid timestamp: {name}."
        )

    return value


# ==========================================
# Legacy transaction conversion helpers
# ==========================================

def _detail_decimal(value):

    result = Decimal(str(float(value)))

    if not result.is_finite():
        raise ValueError(
            "Non-finite numerical result."
        )

    return result


def _detail_order_id(value):

    value = int(value)

    if value <= 0:
        raise ValueError(
            "Invalid numerical order ID."
        )

    return f"BT-{value:08d}"


def _detail_action(value):

    if value == ACTION_BUY:
        return SignalAction.BUY

    if value == ACTION_SELL:
        return SignalAction.SELL

    raise ValueError(
        f"Invalid numerical action: {value}"
    )


def _detail_datetime(value):

    timestamp = _validate_timestamp(
        value,
        "detail_timestamp",
    )

    return pd.Timestamp(
        timestamp,
        unit="ns",
        tz="UTC",
    ).to_pydatetime(warn=False)


def _detail_rejection_reason(
    status,
    order,
    rejected_at,
    terminal_open_at,
):

    status = int(status)

    if status == STATUS_SUCCESS:
        raise ValueError(
            "Successful execution cannot be rejected."
        )

    if status == STATUS_TERMINAL_BUY_REJECTED:
        return (
            "Terminal liquidation: "
            "new BUY orders are not executed "
            "at the final session opening."
        )

    if status == STATUS_TERMINAL_LIQUIDATION_FAILED:
        return "Terminal liquidation failed."

    reason = get_execution_status_message(
        status
    )

    terminal_datetime = _detail_datetime(
        terminal_open_at
    )

    if (
        order.action == SignalAction.SELL
        and order.placed_at == rejected_at
        and rejected_at == terminal_datetime
    ):
        return (
            "Terminal liquidation failed: "
            + reason
        )

    return reason


def _restore_numerical_full_result(state):

    """Restore a numerical FULL result without
    transferring runtime caches or locks.
    """

    if not isinstance(state, tuple):
        raise TypeError(
            "Invalid numerical FULL serialized state."
        )

    if len(state) not in (13, 14):
        raise ValueError(
            "Invalid numerical FULL serialized state length."
        )

    (
        schema_version,
        instrument_id,
        terminal_open_at,
        final_cash,
        order_count,
        fill_count,
        rejection_count,
        pending_order_count,
        equity_count,
        performance,
        final_positions,
        arrays,
        detail_names,
    ) = state[:13]

    if schema_version not in (1, 2) or len(state) != (13 if schema_version == 1 else 14):
        raise ValueError(
            "Unsupported numerical FULL serialization version."
        )

    if detail_names != DETAIL_NAMES:
        raise ValueError(
            "Incompatible numerical FULL detail schema."
        )

    if (
        not isinstance(arrays, tuple)
        or len(arrays) != len(DETAIL_NAMES)
        or not all(
            isinstance(array, _ImmutableArray)
            for array in arrays
        )
    ):
        raise TypeError(
            "Invalid numerical FULL detail storage."
        )

    result = object.__new__(
        NumericalFullResult
    )

    fields = {

        "instrument_id": instrument_id,

        "terminal_open_at": terminal_open_at,

        "final_cash": final_cash,

        "order_count": order_count,

        "fill_count": fill_count,

        "rejection_count": rejection_count,

        "pending_order_count": pending_order_count,

        "equity_count": equity_count,

        "_performance": performance,

        "_final_positions": final_positions,

        "_arrays": arrays,

        "indicator_data": freeze_snapshot(state[13]) if schema_version == 2 else None,

        "_detail_cache": {},

        "_detail_cache_lock": RLock(),

    }

    for name, value in fields.items():

        object.__setattr__(
            result,
            name,
            value,
        )

    profile_count(
        "full_result_deserialized"
    )

    return result


# ==========================================
# Numerical FULL result container
# ==========================================

@dataclass(
    frozen=True,
    slots=True,
    init=False,
    eq=False,
    repr=False,
)
class NumericalFullResult:

    """Self-contained numerical FULL backtest result.

    Timestamp representation:

        order_meta:
            order_id, timestamp_ns, action

        fill_meta:
            order_id, timestamp_ns, action

        rejection_meta:
            order_id, timestamp_ns, status

        equity_times:
            timestamp_ns

    All timestamps are UTC nanoseconds.

    This container does not retain market data,
    prepared market contexts or worker references.
    """

    instrument_id: str
    terminal_open_at: int

    final_cash: Decimal

    order_count: int
    fill_count: int
    rejection_count: int
    pending_order_count: int
    equity_count: int

    _performance: dict
    _final_positions: dict

    _arrays: tuple[
        _ImmutableArray, ...
    ]

    indicator_data: dict | None
    _detail_cache: dict
    _detail_cache_lock: RLock

    def __init__(
        self,
        *,
        instrument_id,
        terminal_open_at,
        summary,
        details,
        indicator_data=None,
    ):

        if (
            not isinstance(instrument_id, str)
            or not instrument_id.strip()
        ):

            raise ValueError(
                "Invalid instrument ID."
            )

        terminal_open_at = (
            _validate_timestamp(
                terminal_open_at,
                "terminal_open_at",
            )
        )

        if not isinstance(
            summary,
            BacktestSummary,
        ):

            raise TypeError(
                "Expected BacktestSummary."
            )

        if not isinstance(
            summary.performance,
            dict,
        ):

            raise TypeError(
                "Invalid performance summary."
            )

        performance = deepcopy(
            summary.performance
        )

        if not isinstance(
            summary.final_positions,
            dict,
        ):

            raise TypeError(
                "Invalid final positions."
            )

        final_positions = dict(
            summary.final_positions
        )

        final_cash = _validate_decimal(
            summary.final_cash,
            "final_cash",
        )

        for instrument, quantity in (
            final_positions.items()
        ):

            if instrument != instrument_id:

                raise ValueError(
                    "Final position instrument mismatch."
                )

            _validate_decimal(
                quantity,
                "final_position",
            )

            if quantity <= 0:

                raise ValueError(
                    "Final position must be positive."
                )

        order_count = _validate_count(
            summary.order_count,
            "order_count",
        )

        fill_count = _validate_count(
            summary.fill_count,
            "fill_count",
        )

        rejection_count = _validate_count(
            summary.rejection_count,
            "rejection_count",
        )

        pending_order_count = _validate_count(
            summary.pending_order_count,
            "pending_order_count",
        )

        equity_count = _validate_count(
            performance["equity_points"],
            "equity_points",
        )

        if equity_count == 0:

            raise ValueError(
                "FULL result requires equity observations."
            )

        if order_count != (
            fill_count
            + rejection_count
            + pending_order_count
        ):

            raise ValueError(
                "Order accounting mismatch."
            )

        if "fill_count" in performance:

            if performance["fill_count"] != fill_count:

                raise ValueError(
                    "Performance fill count mismatch."
                )

        if not isinstance(details, Mapping):

            raise TypeError(
                "Expected numerical detail mapping."
            )

        missing = (
            set(DETAIL_NAMES) - set(details)
        )

        unexpected = (
            set(details) - set(DETAIL_NAMES)
        )

        if missing:

            raise ValueError(
                f"Missing FULL details: {missing}"
            )

        if unexpected:

            raise ValueError(
                f"Unexpected FULL details: {unexpected}"
            )

        specifications = (

            (
                "order_meta",
                np.int64,
                (order_count, 3),
            ),

            (
                "order_quantities",
                np.float64,
                (order_count,),
            ),

            (
                "fill_meta",
                np.int64,
                (fill_count, 3),
            ),

            (
                "fill_values",
                np.float64,
                (fill_count, 4),
            ),

            (
                "rejection_meta",
                np.int64,
                (rejection_count, 3),
            ),

            (
                "pending_order_ids",
                np.int64,
                (pending_order_count,),
            ),

            (
                "equity_times",
                np.int64,
                (equity_count,),
            ),

            (
                "equity_values",
                np.float64,
                (equity_count, 2),
            ),

        )

        arrays = tuple(

            _ImmutableArray.from_array(
                details[name],
                dtype=dtype,
                shape=shape,
            )

            for name, dtype, shape
            in specifications
        )

        object.__setattr__(
            self,
            "instrument_id",
            instrument_id,
        )

        object.__setattr__(
            self,
            "terminal_open_at",
            terminal_open_at,
        )

        object.__setattr__(
            self,
            "final_cash",
            final_cash,
        )

        object.__setattr__(
            self,
            "order_count",
            order_count,
        )

        object.__setattr__(
            self,
            "fill_count",
            fill_count,
        )

        object.__setattr__(
            self,
            "rejection_count",
            rejection_count,
        )

        object.__setattr__(
            self,
            "pending_order_count",
            pending_order_count,
        )

        object.__setattr__(
            self,
            "equity_count",
            equity_count,
        )

        object.__setattr__(
            self,
            "_performance",
            performance,
        )

        object.__setattr__(
            self,
            "_final_positions",
            final_positions,
        )

        object.__setattr__(
            self,
            "_arrays",
            arrays,
        )

        object.__setattr__(self, "indicator_data", freeze_snapshot(indicator_data))

        object.__setattr__(
            self,
            "_detail_cache",
            {},
        )

        object.__setattr__(
            self,
            "_detail_cache_lock",
            RLock(),
        )

    # ======================================
    # Immediate summary access
    # ======================================

    @property
    def result_mode(self):

        return "full"

    @property
    def has_details(self):

        return True

    @property
    def performance(self):

        return deepcopy(
            self._performance
        )

    @property
    def final_positions(self):

        return dict(
            self._final_positions
        )

    @property
    def summary(self):

        return self.to_summary()

    def to_summary(self):

        return BacktestSummary(

            performance=self.performance,

            final_cash=self.final_cash,

            final_positions=self.final_positions,

            order_count=self.order_count,

            fill_count=self.fill_count,

            rejection_count=self.rejection_count,

            pending_order_count=(
                self.pending_order_count
            ),

        )

    # ======================================
    # Immutable numerical detail access
    # ======================================

    def get_detail(self, name):

        try:

            index = DETAIL_NAMES.index(name)

        except ValueError:

            raise KeyError(name) from None

        return self._arrays[index].view()

    @property
    def details(self):

        return {

            name: array.view()

            for name, array in zip(
                DETAIL_NAMES,
                self._arrays,
            )

        }

    @property
    def order_meta(self):

        return self.get_detail(
            "order_meta"
        )

    @property
    def order_quantities(self):

        return self.get_detail(
            "order_quantities"
        )

    @property
    def fill_meta(self):

        return self.get_detail(
            "fill_meta"
        )

    @property
    def fill_values(self):

        return self.get_detail(
            "fill_values"
        )

    @property
    def rejection_meta(self):

        return self.get_detail(
            "rejection_meta"
        )

    @property
    def pending_order_ids(self):

        return self.get_detail(
            "pending_order_ids"
        )

    @property
    def equity_times(self):

        return self.get_detail(
            "equity_times"
        )

    @property
    def equity_values(self):

        return self.get_detail(
            "equity_values"
        )

    # ======================================
    # Lazy order conversion
    # ======================================

    def _build_order(self, meta, quantity):

        return MarketOrder(

            order_id=_detail_order_id(
                meta[0]
            ),

            instrument_id=self.instrument_id,

            action=_detail_action(
                meta[2]
            ),

            quantity=_detail_decimal(
                quantity
            ),

            placed_at=_detail_datetime(
                meta[1]
            ),

        )

    def _get_or_build_order(
        self,
        meta,
        quantity,
    ):

        order_id = int(meta[0])

        with self._detail_cache_lock:

            order_cache = self._detail_cache.setdefault(
                "_order_objects",
                {},
            )

            if order_id in order_cache:

                profile_count(
                    "full_result_order_object_cache_hit"
                )

                return order_cache[order_id]

            profile_count(
                "full_result_order_object_cache_miss"
            )

            order = self._build_order(
                meta,
                quantity,
            )

            order_cache[order_id] = order

            profile_count(
                "full_result_order_objects_created"
            )

            return order

    def _materialize_orders(self):

        with profile_stage(
            "full_result_orders_materialization"
        ):

            metadata = self.order_meta

            quantities = self.order_quantities

            orders = tuple(

                self._get_or_build_order(
                    meta,
                    quantity,
                )

                for meta, quantity in zip(
                    metadata,
                    quantities,
                )

            )

        profile_count(
            "full_result_orders_materialized"
        )

        return orders

    @property
    def orders(self):

        return self._get_or_materialize(
            "orders",
            self._materialize_orders,
        )

    # ======================================
    # Lazy fill conversion
    # ======================================

    def _materialize_fills(self):

        with profile_stage(
            "full_result_fills_materialization"
        ):

            metadata = self.fill_meta

            values = self.fill_values

            fills = tuple(

                TradeFill(

                    order_id=_detail_order_id(
                        meta[0]
                    ),

                    instrument_id=self.instrument_id,

                    action=_detail_action(
                        meta[2]
                    ),

                    quantity=_detail_decimal(
                        row[0]
                    ),

                    price=_detail_decimal(
                        row[1]
                    ),

                    fee=_detail_decimal(
                        row[2]
                    ),

                    tax=_detail_decimal(
                        row[3]
                    ),

                    filled_at=_detail_datetime(
                        meta[1]
                    ),

                )

                for meta, row in zip(
                    metadata,
                    values,
                )

            )

        profile_count(
            "full_result_fills_materialized"
        )

        profile_count(
            "full_result_fill_objects_created",
            len(fills),
        )

        return fills

    @property
    def fills(self):

        return self._get_or_materialize(
            "fills",
            self._materialize_fills,
        )

    # ======================================
    # Selective order conversion
    # ======================================

    def _build_order_lookup(self):

        with profile_stage(
            "full_result_order_lookup_creation"
        ):

            available_ids = self.order_meta[:, 0]

            sorted_rows = np.argsort(
                available_ids,
                kind="stable",
            )

            sorted_ids = available_ids[
                sorted_rows
            ]

            sorted_rows.setflags(
                write=False
            )

            sorted_ids.setflags(
                write=False
            )

        profile_count(
            "full_result_order_lookup_created"
        )

        return (
            sorted_ids,
            sorted_rows,
        )

    def _resolve_selected_order_rows(
        self,
        order_ids,
    ):

        if order_ids.size == 0:

            return np.empty(
                0,
                dtype=np.intp,
            )

        sorted_ids, sorted_rows = (
            self._get_or_materialize(
                "_order_lookup",
                self._build_order_lookup,
            )
        )

        if sorted_ids.size == 0:

            raise ValueError(
                "Unknown numerical order ID."
            )

        indices = np.searchsorted(
            sorted_ids,
            order_ids,
        )

        if np.any(
            indices >= sorted_ids.size
        ):
            raise ValueError(
                "Unknown numerical order ID."
            )

        if np.any(
            sorted_ids[indices] != order_ids
        ):
            raise ValueError(
                "Unknown numerical order ID."
            )

        return sorted_rows[indices]

    # ======================================
    # Lazy rejection conversion
    # ======================================

    def _materialize_rejections(self):

        with profile_stage(
            "full_result_rejections_materialization"
        ):

            metadata = self.rejection_meta

            order_rows = (
                self._resolve_selected_order_rows(
                    metadata[:, 0]
                )
            )

            order_metadata = self.order_meta

            order_quantities = (
                self.order_quantities
            )

            rejections = []

            for meta, row in zip(
                metadata,
                order_rows,
            ):

                order = self._get_or_build_order(
                    order_metadata[row],
                    order_quantities[row],
                )

                rejected_at = _detail_datetime(
                    meta[1]
                )

                reason = _detail_rejection_reason(
                    status=meta[2],
                    order=order,
                    rejected_at=rejected_at,
                    terminal_open_at=(
                        self.terminal_open_at
                    ),
                )

                rejections.append(
                    RejectedOrder(
                        order=order,
                        reason=reason,
                    )
                )

            result = tuple(rejections)

        profile_count(
            "full_result_rejections_materialized"
        )

        profile_count(
            "full_result_rejection_objects_created",
            len(result),
        )

        return result

    @property
    def rejections(self):

        return self._get_or_materialize(
            "rejections",
            self._materialize_rejections,
        )

    # ======================================
    # Lazy pending order conversion
    # ======================================

    def _materialize_pending_orders(self):

        with profile_stage(
            "full_result_pending_orders_materialization"
        ):

            pending_ids = self.pending_order_ids

            order_rows = (
                self._resolve_selected_order_rows(
                    pending_ids
                )
            )

            metadata = self.order_meta

            quantities = self.order_quantities

            result = tuple(

                self._get_or_build_order(
                    metadata[row],
                    quantities[row],
                )

                for row in order_rows

            )

        profile_count(
            "full_result_pending_orders_materialized"
        )

        profile_count(
            "full_result_pending_order_objects_created",
            len(result),
        )

        return result

    @property
    def pending_orders(self):

        return self._get_or_materialize(
            "pending_orders",
            self._materialize_pending_orders,
        )

    # ======================================
    # Lazy equity curve conversion
    # ======================================

    def _materialize_equity_curve(self):

        with profile_stage(
            "full_result_equity_materialization"
        ):

            timestamps = self.equity_times

            values = self.equity_values

            rows = []

            previous_time = None

            for timestamp, row in zip(
                timestamps,
                values,
            ):

                as_of = _detail_datetime(
                    timestamp
                )

                if (
                    previous_time is not None
                    and as_of <= previous_time
                ):
                    raise ValueError(
                        "Equity timestamps must be increasing."
                    )

                rows.append({

                    "as_of": as_of,

                    "cash": _detail_decimal(
                        row[0]
                    ),

                    "equity": _detail_decimal(
                        row[1]
                    ),

                })

                previous_time = as_of

            result = pd.DataFrame(
                rows,
                columns=[
                    "as_of",
                    "cash",
                    "equity",
                ],
            )

        profile_count(
            "full_result_equity_materialized"
        )

        profile_count(
            "full_result_equity_rows_created",
            len(result),
        )

        return result

    @property
    def equity_curve(self):

        with self._detail_cache_lock:

            result = self._get_or_materialize(
                "equity_curve",
                self._materialize_equity_curve,
            )

            with profile_stage(
                "full_result_equity_cache_copy"
            ):

                return result.copy(deep=True)

    # ======================================
    # Legacy FULL result conversion
    # ======================================

    def to_backtest_result(self) -> BacktestResult:

        """Materialize a legacy FULL backtest result.

        This operation explicitly materializes
        all transaction details and the equity
        curve without recalculating performance.
        """

        with profile_stage(
            "full_result_legacy_materialization"
        ):

            result = BacktestResult(

                orders=self.orders,

                fills=self.fills,

                rejections=self.rejections,

                pending_orders=self.pending_orders,

                equity_curve=self.equity_curve,
                indicator_data=self.indicator_data,

                final_cash=self.final_cash,

                final_positions=self.final_positions,

            )

        profile_count(
            "full_result_legacy_materialized"
        )

        return result

    # ======================================
    # Cross-process serialization
    # ======================================

    def __reduce__(self):

        """Serialize only the canonical numerical
        result, excluding all runtime caches.
        """

        with profile_stage(
            "full_result_serialization_state"
        ):

            state = (

                2,

                self.instrument_id,

                self.terminal_open_at,

                self.final_cash,

                self.order_count,

                self.fill_count,

                self.rejection_count,

                self.pending_order_count,

                self.equity_count,

                self._performance,

                self._final_positions,

                self._arrays,

                DETAIL_NAMES,

                self.indicator_data,

            )

        profile_count(
            "full_result_serialized"
        )

        return (
            _restore_numerical_full_result,
            (state,),
        )

    # ======================================
    # Thread-safe lazy detail cache
    # ======================================

    def _get_or_materialize(
        self,
        name,
        factory,
    ):

        with self._detail_cache_lock:

            if name in self._detail_cache:

                profile_count(
                    "full_result_detail_cache_hit"
                )

                profile_count(
                    f"full_result_{name}_cache_hit"
                )

                return self._detail_cache[name]

            profile_count(
                "full_result_detail_cache_miss"
            )

            profile_count(
                f"full_result_{name}_cache_miss"
            )

            value = factory()

            self._detail_cache[name] = value

            return value

    def get_materialized_details(self):

        with self._detail_cache_lock:

            return tuple(

                name

                for name in (
                    "orders",
                    "fills",
                    "rejections",
                    "pending_orders",
                    "equity_curve",
                )

                if name in self._detail_cache

            )

    def clear_detail_cache(self):

        with self._detail_cache_lock:

            self._detail_cache.clear()

        profile_count(
            "full_result_detail_cache_cleared"
        )

    # ======================================
    # Memory information
    # ======================================

    @property
    def detail_memory_bytes(self):

        return sum(
            array.nbytes
            for array in self._arrays
        ) + sum(a.nbytes for a in (self.indicator_data or {}).values())

    def get_detail_memory_info(self):

        return {

            name: array.nbytes

            for name, array in zip(
                DETAIL_NAMES,
                self._arrays,
            )

        }

    # ======================================
    # Debug information
    # ======================================

    def get_info(self):

        materialized_details = (
            self.get_materialized_details()
        )

        return {

            "result_mode": self.result_mode,

            "instrument_id": self.instrument_id,

            "terminal_open_at":
                self.terminal_open_at,

            "has_details": self.has_details,

            "performance_metric_count":
                len(self._performance),

            "order_count":
                self.order_count,

            "fill_count":
                self.fill_count,

            "rejection_count":
                self.rejection_count,

            "pending_order_count":
                self.pending_order_count,

            "equity_count":
                self.equity_count,

            "detail_array_count":
                len(self._arrays),

            "detail_memory_bytes":
                self.detail_memory_bytes,

            "detail_memory":
                self.get_detail_memory_info(),

            "timestamp_unit":
                "ns",

            "timestamp_timezone":
                "UTC",

            "immutable_detail_storage":
                True,

            "market_data_dependency":
                False,

            "lazy_materialization": True,

            "lazy_detail_cache": True,

            "thread_safe_detail_cache": True,

            "shared_order_objects": True,

            "order_lookup_cache": True,

            "equity_curve_defensive_copy": True,

            "legacy_result_conversion": True,

            "pickle_serialization": True,

            "serialization_schema_version": 2,

            "serialization_includes_cache": False,

            "legacy_datetime_precision": "microseconds",

            "materialized_details":
                list(materialized_details),

            "materialized_detail_count":
                len(materialized_details),

        }

    def __repr__(self):

        return (

            "NumericalFullResult("

            f"instrument_id={self.instrument_id!r}, "

            f"orders={self.order_count}, "

            f"fills={self.fill_count}, "

            f"rejections={self.rejection_count}, "

            f"pending={self.pending_order_count}, "

            f"equity_points={self.equity_count}, "

            f"detail_bytes={self.detail_memory_bytes}"

            ")"

        )


# ==========================================
# Module information
# ==========================================

def get_numerical_full_result_info():

    """Describe numerical FULL result capabilities."""

    return {

        "result_mode":
            "full",

        "summary_preserved":
            True,

        "detail_arrays":
            list(DETAIL_NAMES),

        "immutable_detail_storage":
            True,

        "independent_timestamp_storage":
            True,

        "timestamp_dtype":
            "int64",

        "timestamp_unit":
            "nanoseconds",

        "timestamp_timezone":
            "UTC",

        "legacy_datetime_precision":
            "microseconds",

        "numeric_dtype":
            "float64",

        "market_data_dependency":
            False,

        "worker_dependency":
            False,

        "detail_shape_validation":
            True,

        "order_accounting_validation":
            True,

        "detail_memory_reporting":
            True,

        "summary_conversion":
            True,

        "event_index_conversion":
            False,

        "semantic_detail_validation":
            False,

        "lazy_materialization":
            True,

        "lazy_detail_properties": [

            "orders",

            "fills",

            "rejections",

            "pending_orders",

            "equity_curve",

        ],

        "lazy_detail_cache": True,

        "thread_safe_detail_cache": True,

        "shared_order_objects": True,

        "order_lookup_cache": True,

        "equity_curve_defensive_copy": True,

        "detail_cache_clear_supported": True,

        "materialization_state_reporting": True,

        "legacy_result_conversion": True,

        "performance_recalculation": False,

        "pickle_serialization": True,

        "serialization_schema_version": 2,

        "serialization_includes_cache": False,

        "serialization_includes_lock": False,

        "deserialization_restores_empty_cache": True,

        "backend_integration":
            True,

        "integrated_backends": [
            "numpy",
            "numba",
        ],

        "default_backend_full_result": True,

        "legacy_backend_full_result_supported": True,

        "legacy_backend_full_result_option":
            "legacy_full_result",

    }
    
