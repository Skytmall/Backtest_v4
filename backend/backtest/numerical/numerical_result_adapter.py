
"""Convert numerical results into existing backtest contracts."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd

from backend.backtest.numerical.numerical_full_result import (
    NumericalFullResult,
)

from backend.backtest.backtest_profiler import (
    profile_stage,
    profile_count,
)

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

from backend.backtest.numerical.numerical_market_data import (
    NumericalMarketData,
)

from backend.backtest.numerical.numerical_backtest import (
    NumericalBacktestResult,
    STATUS_TERMINAL_BUY_REJECTED,
    STATUS_TERMINAL_LIQUIDATION_FAILED,
)

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_BUY,
    ACTION_SELL,
    STATUS_SUCCESS,
    get_execution_status_message,
)


__version__ = "1.2.1"


# ==========================================
# Numeric conversion
# ==========================================

def _decimal(value):

    result = Decimal(str(float(value)))

    if not result.is_finite():
        raise ValueError(
            "Non-finite numerical result."
        )

    return result


def _optional_decimal(value):

    if value is None:
        return None

    return _decimal(value)


# ==========================================
# Order conversion
# ==========================================

def _order_id(value):

    value = int(value)

    if value <= 0:
        raise ValueError(
            "Invalid numerical order ID."
        )

    return f"BT-{value:08d}"


def _signal_action(value):

    if value == ACTION_BUY:
        return SignalAction.BUY

    if value == ACTION_SELL:
        return SignalAction.SELL

    raise ValueError(
        f"Invalid numerical action: {value}"
    )


# ==========================================
# Timestamp conversion
# ==========================================

def _event_datetime(
    market_data,
    event_index,
):

    event_index = int(event_index)

    if not 0 <= event_index < market_data.event_count:
        raise IndexError(
            "Event index out of range."
        )

    return pd.Timestamp(
        int(
            market_data.event_times[
                event_index
            ]
        ),
        unit="ns",
        tz="UTC",
    ).to_pydatetime(warn=False)


# ==========================================
# Position conversion
# ==========================================

def _convert_positions(positions):

    result = {}

    for instrument, quantity in positions.items():

        quantity = _decimal(quantity)

        if quantity < 0:
            raise ValueError(
                "Negative position."
            )

        if quantity > 0:

            result[instrument] = quantity

    return result


# ==========================================
# Rejection conversion
# ==========================================

def _rejection_reason(
    status,
    order,
    rejected_at,
    market_data,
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

    terminal_datetime = pd.Timestamp(
        market_data.terminal_open_at,
        unit="ns",
        tz="UTC",
    ).to_pydatetime(warn=False)

    # A liquidation order is created and executed
    # at the terminal opening itself.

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


# ==========================================
# Performance summary conversion
# ==========================================

_DECIMAL_METRICS = (
    "initial_equity",
    "final_equity",
    "absolute_return",
    "total_return_pct",
    "highest_equity",
    "lowest_equity",
    "max_drawdown_pct",
    "win_rate",
    "profit_factor",
    "average_trade_return_pct",
    "average_win",
    "average_loss",
    "gross_profit",
    "gross_loss",
    "net_realized_profit",
    "total_fee",
    "total_tax",
)


def convert_performance_summary(
    performance,
):
    """Normalize numerical performance result types."""

    if not isinstance(performance, dict):
        raise TypeError(
            "Performance summary must be a dictionary."
        )

    result = performance.copy()

    for key in _DECIMAL_METRICS:

        if key in result:

            result[key] = _optional_decimal(
                result[key]
            )

    if "open_positions" in result:

        result["open_positions"] = (
            _convert_positions(
                result["open_positions"]
            )
        )

    return result


# ==========================================
# SUMMARY conversion
# ==========================================

def convert_to_backtest_summary(
    result: NumericalBacktestResult,
) -> BacktestSummary:

    if not isinstance(
        result,
        NumericalBacktestResult,
    ):
        raise TypeError(
            "Invalid numerical backtest result."
        )

    return BacktestSummary(
        performance=convert_performance_summary(
            result.performance
        ),

        final_cash=_decimal(
            result.final_cash
        ),

        final_positions=_convert_positions(
            result.final_positions
        ),

        order_count=result.order_count,

        fill_count=result.fill_count,

        rejection_count=result.rejection_count,

        pending_order_count=(
            result.pending_order_count
        ),
    )


# ==========================================
# FULL output validation
# ==========================================

def _validate_details(result):

    details = result.details

    if details is None:
        raise ValueError(
            "FULL result details are required."
        )

    expected_shapes = {

        "order_meta":
            (result.order_count, 3),

        "order_quantities":
            (result.order_count,),

        "fill_meta":
            (result.fill_count, 3),

        "fill_values":
            (result.fill_count, 4),

        "rejection_meta":
            (result.rejection_count, 3),

        "pending_order_ids":
            (result.pending_order_count,),

        "equity_events":
            (result.performance["equity_points"],),

        "equity_values":
            (result.performance["equity_points"], 2),
    }

    for key, expected in expected_shapes.items():

        if key not in details:
            raise ValueError(
                f"Missing result details: {key}"
            )

        if details[key].shape != expected:
            raise ValueError(
                f"Invalid result shape: {key}"
            )

    if result.order_count != (
        result.fill_count
        + result.rejection_count
        + result.pending_order_count
    ):
        raise ValueError(
            "Order accounting mismatch."
        )

    return details


# ==========================================
# Rebuild MarketOrder objects
# ==========================================

def _convert_orders(
    details,
    market_data,
):

    orders = []

    order_index = {}

    for meta, quantity in zip(
        details["order_meta"],
        details["order_quantities"],
    ):

        numerical_id = int(meta[0])

        if numerical_id in order_index:
            raise ValueError(
                "Duplicate order ID."
            )

        order = MarketOrder(
            order_id=_order_id(
                numerical_id
            ),

            instrument_id=(
                market_data.instrument_id
            ),

            action=_signal_action(
                meta[2]
            ),

            quantity=_decimal(
                quantity
            ),

            placed_at=_event_datetime(
                market_data,
                meta[1],
            ),
        )

        orders.append(order)

        order_index[numerical_id] = order

    return tuple(orders), order_index


# ==========================================
# Rebuild TradeFill objects
# ==========================================

def _convert_fills(
    details,
    market_data,
    order_index,
    processed_ids,
):

    fills = []

    for meta, values in zip(
        details["fill_meta"],
        details["fill_values"],
    ):

        numerical_id = int(meta[0])

        if numerical_id in processed_ids:
            raise ValueError(
                "Duplicate order execution."
            )

        order = order_index[numerical_id]

        action = _signal_action(
            meta[2]
        )

        quantity = _decimal(
            values[0]
        )

        filled_at = _event_datetime(
            market_data,
            meta[1],
        )

        if (
            action != order.action
            or quantity != order.quantity
            or filled_at < order.placed_at
        ):
            raise ValueError(
                "Fill and order mismatch."
            )

        fill = TradeFill(
            order_id=order.order_id,

            instrument_id=(
                market_data.instrument_id
            ),

            action=action,

            quantity=quantity,

            price=_decimal(
                values[1]
            ),

            fee=_decimal(
                values[2]
            ),

            tax=_decimal(
                values[3]
            ),

            filled_at=filled_at,
        )

        fills.append(fill)

        processed_ids.add(
            numerical_id
        )

    return tuple(fills)


# ==========================================
# Rebuild rejected orders
# ==========================================

def _convert_rejections(
    details,
    market_data,
    order_index,
    processed_ids,
):

    rejections = []

    for meta in details["rejection_meta"]:

        numerical_id = int(meta[0])

        if numerical_id in processed_ids:
            raise ValueError(
                "Duplicate order outcome."
            )

        order = order_index[numerical_id]

        rejected_at = _event_datetime(
            market_data,
            meta[1],
        )

        reason = _rejection_reason(
            meta[2],
            order,
            rejected_at,
            market_data,
        )

        rejections.append(
            RejectedOrder(
                order=order,
                reason=reason,
            )
        )

        processed_ids.add(
            numerical_id
        )

    return tuple(rejections)


# ==========================================
# Rebuild pending orders
# ==========================================

def _convert_pending_orders(
    details,
    order_index,
    processed_ids,
):

    pending = []

    for value in details["pending_order_ids"]:

        numerical_id = int(value)

        if numerical_id in processed_ids:
            raise ValueError(
                "Order already processed."
            )

        pending.append(
            order_index[numerical_id]
        )

        processed_ids.add(
            numerical_id
        )

    return tuple(pending)


# ==========================================
# Rebuild equity curve
# ==========================================

def _convert_equity_curve(
    details,
    market_data,
):

    rows = []

    previous_time = None

    for event_index, values in zip(
        details["equity_events"],
        details["equity_values"],
    ):

        timestamp = _event_datetime(
            market_data,
            event_index,
        )

        if (
            previous_time is not None
            and timestamp <= previous_time
        ):
            raise ValueError(
                "Equity timestamps must be increasing."
            )

        previous_time = timestamp

        rows.append({
            "as_of": timestamp,

            "cash": _decimal(
                values[0]
            ),

            "equity": _decimal(
                values[1]
            ),
        })

    return pd.DataFrame(
        rows,
        columns=[
            "as_of",
            "cash",
            "equity",
        ],
    )


# ==========================================
# FULL result conversion
# ==========================================

def convert_to_backtest_result(
    result: NumericalBacktestResult,
    market_data: NumericalMarketData,
) -> BacktestResult:

    if not isinstance(
        result,
        NumericalBacktestResult,
    ):
        raise TypeError(
            "Invalid numerical backtest result."
        )

    if not isinstance(
        market_data,
        NumericalMarketData,
    ):
        raise TypeError(
            "Invalid numerical market data."
        )

    if result.result_mode != "full":
        raise ValueError(
            "Cannot rebuild FULL from SUMMARY."
        )

    details = _validate_details(
        result
    )

    orders, order_index = (
        _convert_orders(
            details,
            market_data,
        )
    )

    processed_ids = set()

    fills = _convert_fills(
        details,
        market_data,
        order_index,
        processed_ids,
    )

    rejections = _convert_rejections(
        details,
        market_data,
        order_index,
        processed_ids,
    )

    pending = _convert_pending_orders(
        details,
        order_index,
        processed_ids,
    )

    if processed_ids != set(order_index):
        raise ValueError(
            "Unaccounted numerical orders."
        )

    equity_curve = _convert_equity_curve(
        details,
        market_data,
    )

    return BacktestResult(
        orders=orders,

        fills=fills,

        rejections=rejections,

        pending_orders=pending,

        equity_curve=equity_curve,

        final_cash=_decimal(
            result.final_cash
        ),

        final_positions=_convert_positions(
            result.final_positions
        ),
        indicator_data=result.indicator_data,
    )


# ==========================================
# Independent numerical FULL validation
# ==========================================

def _validate_numerical_detail_types(details):

    expected_dtypes = {
        "order_meta": np.int64,
        "order_quantities": np.float64,
        "fill_meta": np.int64,
        "fill_values": np.float64,
        "rejection_meta": np.int64,
        "pending_order_ids": np.int64,
        "equity_events": np.int64,
        "equity_values": np.float64,
    }

    if set(details) != set(expected_dtypes):
        raise ValueError(
            "Unexpected numerical detail fields."
        )

    for name, dtype in expected_dtypes.items():

        array = details[name]

        if not isinstance(array, np.ndarray):
            raise TypeError(
                f"Invalid detail array: {name}"
            )

        if array.dtype != np.dtype(dtype):
            raise TypeError(
                f"Invalid detail dtype: {name}"
            )


def _validate_event_indices(
    indices,
    event_count,
    name,
):

    if indices.size == 0:
        return

    if (
        np.any(indices < 0)
        or np.any(indices >= event_count)
    ):
        raise IndexError(
            f"Event index out of range: {name}"
        )


def _resolve_order_rows(
    ids,
    sorted_ids,
    sorted_rows,
):

    if ids.size == 0:
        return np.empty(
            0,
            dtype=np.intp,
        )

    if sorted_ids.size == 0:
        raise ValueError(
            "Unknown numerical order ID."
        )

    indices = np.searchsorted(
        sorted_ids,
        ids,
    )

    if np.any(indices >= sorted_ids.size):
        raise ValueError(
            "Unknown numerical order ID."
        )

    if np.any(sorted_ids[indices] != ids):
        raise ValueError(
            "Unknown numerical order ID."
        )

    return sorted_rows[indices]


def _validate_numerical_detail_values(
    result,
    details,
    market_data,
):

    orders = details["order_meta"]
    order_quantities = details["order_quantities"]

    fills = details["fill_meta"]
    fill_values = details["fill_values"]

    rejections = details["rejection_meta"]

    pending_ids = details["pending_order_ids"]

    equity_events = details["equity_events"]
    equity_values = details["equity_values"]

    order_ids = orders[:, 0]
    event_count = market_data.event_count

    # Validate event references.

    for name, indices in (
        ("orders", orders[:, 1]),
        ("fills", fills[:, 1]),
        ("rejections", rejections[:, 1]),
        ("equity", equity_events),
    ):

        _validate_event_indices(
            indices,
            event_count,
            name,
        )

    # Validate order identifiers.

    if np.any(order_ids <= 0):
        raise ValueError(
            "Invalid numerical order ID."
        )

    sorted_rows = np.argsort(
        order_ids,
        kind="stable",
    )

    sorted_ids = order_ids[sorted_rows]

    if np.any(
        sorted_ids[1:] == sorted_ids[:-1]
    ):
        raise ValueError(
            "Duplicate order ID."
        )

    # Validate order actions and quantities.

    if np.any(
        (orders[:, 2] != ACTION_BUY)
        & (orders[:, 2] != ACTION_SELL)
    ):
        raise ValueError(
            "Invalid numerical order action."
        )

    if (
        not np.isfinite(order_quantities).all()
        or np.any(order_quantities <= 0.0)
    ):
        raise ValueError(
            "Invalid numerical order quantity."
        )

    # Validate fill values.

    if not np.isfinite(fill_values).all():
        raise ValueError(
            "Non-finite fill values."
        )

    if np.any(fill_values[:, :2] <= 0.0):
        raise ValueError(
            "Invalid fill quantity or price."
        )

    if np.any(fill_values[:, 2:] < 0.0):
        raise ValueError(
            "Invalid fill costs."
        )

    # Resolve fill references.

    fill_rows = _resolve_order_rows(
        fills[:, 0],
        sorted_ids,
        sorted_rows,
    )

    if np.any(
        fills[:, 2] != orders[fill_rows, 2]
    ):
        raise ValueError(
            "Fill and order action mismatch."
        )

    if np.any(
        fill_values[:, 0]
        != order_quantities[fill_rows]
    ):
        raise ValueError(
            "Fill and order quantity mismatch."
        )

    event_times = market_data.event_times

    fill_times = event_times[fills[:, 1]]

    placed_times = event_times[
        orders[fill_rows, 1]
    ]

    if np.any(
        np.floor_divide(fill_times, 1000)
        < np.floor_divide(placed_times, 1000)
    ):
        raise ValueError(
            "Fill precedes order placement."
        )

    # Validate rejection references.

    rejection_rows = _resolve_order_rows(
        rejections[:, 0],
        sorted_ids,
        sorted_rows,
    )

    if np.any(
        rejections[:, 2] == STATUS_SUCCESS
    ):
        raise ValueError(
            "Successful execution cannot be rejected."
        )

    rejection_times = event_times[
        rejections[:, 1]
    ]

    rejected_order_times = event_times[
        orders[rejection_rows, 1]
    ]

    if np.any(
        np.floor_divide(rejection_times, 1000)
        < np.floor_divide(
            rejected_order_times,
            1000,
        )
    ):
        raise ValueError(
            "Rejection precedes order placement."
        )

    # Validate pending order references.

    _resolve_order_rows(
        pending_ids,
        sorted_ids,
        sorted_rows,
    )

    # Each order must have exactly one outcome.

    outcome_ids = np.concatenate((
        fills[:, 0],
        rejections[:, 0],
        pending_ids,
    ))

    if not np.array_equal(
        np.sort(outcome_ids),
        sorted_ids,
    ):
        raise ValueError(
            "Duplicate or unaccounted order outcomes."
        )

    # Validate equity curve.

    if not np.isfinite(equity_values).all():
        raise ValueError(
            "Non-finite equity values."
        )

    if np.any(equity_values < 0.0):
        raise ValueError(
            "Negative cash or equity."
        )

    equity_times = event_times[equity_events]

    if np.any(
        equity_times[1:] <= equity_times[:-1]
    ):
        raise ValueError(
            "Equity timestamps must be increasing."
        )

    # Preserve legacy Python datetime precision.
    # Python datetime supports microseconds,
    # while numerical timestamps use nanoseconds.

    equity_times_us = np.floor_divide(
        equity_times,
        1000,
    )

    if np.any(
        equity_times_us[1:]
        <= equity_times_us[:-1]
    ):
        raise ValueError(
            "Equity timestamps must be increasing "
            "at legacy datetime precision."
        )


def _replace_event_indices(
    metadata,
    event_times,
):

    result = metadata.copy(order="C")

    result[:, 1] = event_times[
        metadata[:, 1]
    ]

    return result


# ==========================================
# Independent numerical FULL conversion
# ==========================================

def convert_to_numerical_full_result(
    result: NumericalBacktestResult,
    market_data: NumericalMarketData,
) -> NumericalFullResult:

    """Build a self-contained numerical FULL result.

    Preserve performance statistics and numerical
    details without rebuilding legacy transaction
    objects or DataFrames.
    """

    if not isinstance(
        result,
        NumericalBacktestResult,
    ):
        raise TypeError(
            "Invalid numerical backtest result."
        )

    if not isinstance(
        market_data,
        NumericalMarketData,
    ):
        raise TypeError(
            "Invalid numerical market data."
        )

    if result.result_mode != "full":
        raise ValueError(
            "Cannot rebuild FULL from SUMMARY."
        )

    with profile_stage(
        "full_result_validation"
    ):

        details = _validate_details(
            result
        )

        _validate_numerical_detail_types(
            details
        )

        _validate_numerical_detail_values(
            result,
            details,
            market_data,
        )

    with profile_stage(
        "full_result_timestamp_conversion"
    ):

        event_times = market_data.event_times

        independent_details = {

            "order_meta":
                _replace_event_indices(
                    details["order_meta"],
                    event_times,
                ),

            "order_quantities":
                details["order_quantities"],

            "fill_meta":
                _replace_event_indices(
                    details["fill_meta"],
                    event_times,
                ),

            "fill_values":
                details["fill_values"],

            "rejection_meta":
                _replace_event_indices(
                    details["rejection_meta"],
                    event_times,
                ),

            "pending_order_ids":
                details["pending_order_ids"],

            "equity_times":
                event_times[
                    details["equity_events"]
                ],

            "equity_values":
                details["equity_values"],

        }

    with profile_stage(
        "full_result_summary_conversion"
    ):

        summary = convert_to_backtest_summary(
            result
        )

    with profile_stage(
        "full_result_container_creation"
    ):

        full_result = NumericalFullResult(

            instrument_id=(
                market_data.instrument_id
            ),

            terminal_open_at=(
                market_data.terminal_open_at
            ),

            summary=summary,

            details=independent_details,
            indicator_data=result.indicator_data,

        )

    profile_count(
        "numerical_full_result_created"
    )

    profile_count(
        "numerical_full_detail_bytes",
        full_result.detail_memory_bytes,
    )

    return full_result


# ==========================================
# Unified public interface
# ==========================================

def adapt_numerical_result(
    result: NumericalBacktestResult,
    market_data: NumericalMarketData,
) -> BacktestResult | BacktestSummary:

    """Convert to the existing public result contract."""

    if result.result_mode == "summary":

        return convert_to_backtest_summary(
            result
        )

    if result.result_mode == "full":

        return convert_to_backtest_result(
            result,
            market_data,
        )

    raise ValueError(
        "Unsupported numerical result mode."
    )


# ==========================================
# Debug interface
# ==========================================

def get_numerical_result_adapter_info():
    """Describe numerical result adapter capabilities.

    @debug
    """

    return {
        "module": "numerical_result_adapter",

        "version": __version__,

        "supported_modes": [
            "full",
            "summary",
        ],

        "full_output": "BacktestResult",

        "numerical_full_output":
            "NumericalFullResult",

        "numerical_full_conversion": True,

        "independent_full_timestamps": True,

        "numerical_detail_validation": True,

        "immutable_full_detail_storage": True,

        "numerical_full_default": True,

        "numerical_full_default_scope":
            "numpy_numba_backend",

        "backend_full_output":
            "NumericalFullResult",

        "legacy_full_output":
            "BacktestResult",

        "legacy_full_result_supported": True,

        "legacy_full_result_option":
            "legacy_full_result",

        "legacy_full_result_option_default": False,

        "adapter_full_output":
            "BacktestResult",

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

        "legacy_datetime_precision":
            "microseconds",

        "full_timestamp_storage":
            "nanoseconds",

        "legacy_datetime_precision_validation": True,

        "numerical_full_backend_integration": True,

        "integrated_numerical_backends": [
            "numpy",
            "numba",
        ],

        "summary_output": "BacktestSummary",

        "rebuilds_orders": True,

        "rebuilds_fills": True,

        "rebuilds_rejections": True,

        "rebuilds_pending_orders": True,

        "rebuilds_equity_curve": True,

        "converts_decimal_types": True,

        "recalculates_performance": False,

        "restores_original_decimal_precision": False,

        "summary_to_full_supported": False,
    }
