
"""Numerical event-driven backtest core for Backtest_v4."""

from __future__ import annotations

from contextlib import nullcontext
from backend.backtest.backtest_profiler import profile_count

from backend.backtest.backtest_profiler import profile_stage

from dataclasses import dataclass, field

import numpy as np

from backend.backtest.indicator_snapshot import snapshot

from backend.backtest.numerical.numerical_market_data import (
    NumericalMarketData,
    EVENT_OPEN,
)

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_HOLD,
    ACTION_BUY,
    ACTION_SELL,
    STATUS_SUCCESS,
    STATUS_INVALID_QUANTITY,
    calculate_transaction_costs,
    apply_position_fill,
    calculate_position_equity,
)

from backend.backtest.numerical.numerical_strategy import (
    NumericalStrategySignals,
    resolve_indicator_signal,
)

from backend.backtest.numerical.numerical_performance import (
    initialize_performance,
    update_fill,
    update_equity,
    build_performance_summary,
)


__version__ = "1.2.0"


# ==========================================
# Execution statuses
# ==========================================

STATUS_TERMINAL_BUY_REJECTED = 100

STATUS_TERMINAL_LIQUIDATION_FAILED = 101


# ==========================================
# Numerical execution helper
# ==========================================

def execute_order(
    cash,
    position,
    action,
    quantity,
    price,
    commission_rate,
    sell_tax_rate,
    float_state,
    int_state,
    lot_quantities,
    lot_costs,
):
    """Execute one order and update accepted-fill statistics."""

    gross, fee, tax = calculate_transaction_costs(
        action,
        quantity,
        price,
        commission_rate,
        sell_tax_rate,
    )

    status, next_cash, next_position = (
        apply_position_fill(
            cash,
            position,
            action,
            quantity,
            price,
            fee,
            tax,
        )
    )

    if status == STATUS_SUCCESS:

        update_fill(
            float_state,
            int_state,
            lot_quantities,
            lot_costs,
            action,
            quantity,
            price,
            fee,
            tax,
        )

    return (
        status,
        next_cash,
        next_position,
        fee,
        tax,
    )


# ==========================================
# Numerical event loop
# ==========================================

def numerical_backtest_kernel(
    event_times,
    event_kinds,
    event_rows,
    decision_mask,
    valuation_rows,
    valuation_days,
    open_prices,
    close_prices,
    entry_signals,
    exit_signals,
    order_quantities,
    valid_signals,
    terminal_open_at,
    liquidate_at_final_open,
    initial_cash,
    commission_rate,
    sell_tax_rate,
    float_state,
    int_state,
    lot_quantities,
    lot_costs,
    record_details,
    event_year_slots=None,
    year_trade_counts=None,
    year_observed=None,
    buy_cash_ratio=0.0,
    sell_position_ratio=0.0,
    sizing_mode=0, sizing_buy=False, sizing_sell=False, sizing_value=0.0, sizing_basis=0,
):
    """Execute numerical events in chronological order.

    The kernel receives numerical arrays and scalar values.

    No DataFrame, Decimal, strategy objects, datetime
    objects or dictionaries are required.
    """

    cash = initial_cash
    position = 0.0

    bar_count = len(open_prices)
    event_count = len(event_times)

    # One strategy order per decision, plus terminal liquidation.
    capacity = bar_count + 1

    order_count = 0
    fill_count = 0
    rejection_count = 0
    equity_count = 0

    # Pending order queue.

    pending_ids = np.empty(
        capacity,
        dtype=np.int64,
    )

    pending_actions = np.empty(
        capacity,
        dtype=np.int8,
    )

    pending_quantities = np.empty(
        capacity,
        dtype=np.float64,
    )

    pending_times = np.empty(
        capacity,
        dtype=np.int64,
    )

    pending_head = 0
    pending_tail = 0

    # Full output is allocated only when requested.

    detail_capacity = (
        capacity if record_details else 0
    )

    equity_capacity = (
        bar_count if record_details else 0
    )

    # Order integer columns:
    # order ID, event index, action.

    order_meta = np.empty(
        (detail_capacity, 3),
        dtype=np.int64,
    )

    order_values = np.empty(
        detail_capacity,
        dtype=np.float64,
    )

    # Fill integer columns:
    # order ID, event index, action.

    fill_meta = np.empty(
        (detail_capacity, 3),
        dtype=np.int64,
    )

    # Fill numeric columns:
    # quantity, price, fee, tax.

    fill_values = np.empty(
        (detail_capacity, 4),
        dtype=np.float64,
    )

    # Rejection columns:
    # order ID, event index, status.

    rejection_meta = np.empty(
        (detail_capacity, 3),
        dtype=np.int64,
    )

    equity_events = np.empty(
        equity_capacity,
        dtype=np.int64,
    )

    # Equity numeric columns:
    # cash, equity.

    equity_values = np.empty(
        (equity_capacity, 2),
        dtype=np.float64,
    )

    for event_index in range(event_count):

        event_time = event_times[event_index]
        event_kind = event_kinds[event_index]
        market_row = event_rows[event_index]

        # ==================================
        # Opening event
        # ==================================

        if event_kind == EVENT_OPEN:

            price = open_prices[market_row]

            is_terminal = (
                liquidate_at_final_open
                and event_time == terminal_open_at
            )

            # Execute eligible pending orders in FIFO order.

            while pending_head < pending_tail:

                queue_index = pending_head

                placed_at = pending_times[
                    queue_index
                ]

                # Orders cannot execute at their own
                # decision timestamp.

                if placed_at >= event_time:
                    break

                order_id = pending_ids[
                    queue_index
                ]

                action = pending_actions[
                    queue_index
                ]

                quantity = pending_quantities[
                    queue_index
                ]

                pending_head += 1

                # No new BUY on the terminal opening.

                if is_terminal and action == ACTION_BUY:

                    if record_details:

                        rejection_meta[
                            rejection_count, 0
                        ] = order_id

                        rejection_meta[
                            rejection_count, 1
                        ] = event_index

                        rejection_meta[
                            rejection_count, 2
                        ] = STATUS_TERMINAL_BUY_REJECTED

                    rejection_count += 1

                    continue

                overridden = False
                if action == ACTION_BUY:
                    unit = price * (1.0 + commission_rate)
                    if buy_cash_ratio > 0.0:
                        basis = initial_cash if sizing_basis == 1 else (cash + position * price if sizing_basis == 2 else cash)
                        quantity = np.floor(min(cash, basis * buy_cash_ratio) / unit)
                        overridden = True
                    elif sizing_buy and sizing_mode == 2:
                        quantity = sizing_value
                        overridden = True
                    elif sizing_buy and sizing_mode == 3:
                        quantity = np.floor(min(cash, sizing_value) / unit)
                        overridden = True
                elif action == ACTION_SELL:
                    if sell_position_ratio > 0.0:
                        quantity = np.floor(position * sell_position_ratio)
                        overridden = True
                    elif sizing_sell and sizing_mode == 2:
                        quantity = min(position, sizing_value)
                        overridden = True
                    elif sizing_sell and sizing_mode == 3:
                        quantity = min(position, np.floor(sizing_value / price))
                        overridden = True
                if overridden and quantity <= 0.0:
                    if record_details:
                        rejection_meta[rejection_count, 0] = order_id
                        rejection_meta[rejection_count, 1] = event_index
                        rejection_meta[rejection_count, 2] = STATUS_INVALID_QUANTITY
                    rejection_count += 1
                    continue
                if overridden and record_details:
                    order_values[order_id - 1] = quantity

                (
                    status,
                    cash,
                    position,
                    fee,
                    tax,
                ) = execute_order(
                    cash,
                    position,
                    action,
                    quantity,
                    price,
                    commission_rate,
                    sell_tax_rate,
                    float_state,
                    int_state,
                    lot_quantities,
                    lot_costs,
                )

                if status == STATUS_SUCCESS:

                    if event_year_slots is not None and action == ACTION_SELL:
                        year_trade_counts[event_year_slots[event_index]] += 1
                    if record_details:

                        fill_meta[
                            fill_count, 0
                        ] = order_id

                        fill_meta[
                            fill_count, 1
                        ] = event_index

                        fill_meta[
                            fill_count, 2
                        ] = action

                        fill_values[
                            fill_count, 0
                        ] = quantity

                        fill_values[
                            fill_count, 1
                        ] = price

                        fill_values[
                            fill_count, 2
                        ] = fee

                        fill_values[
                            fill_count, 3
                        ] = tax

                    fill_count += 1

                else:

                    if record_details:

                        rejection_meta[
                            rejection_count, 0
                        ] = order_id

                        rejection_meta[
                            rejection_count, 1
                        ] = event_index

                        rejection_meta[
                            rejection_count, 2
                        ] = status

                    rejection_count += 1

            # ==============================
            # Terminal liquidation
            # ==============================

            if is_terminal and position > 0.0:

                quantity = position
                order_id = order_count + 1

                if record_details:

                    order_meta[
                        order_count, 0
                    ] = order_id

                    order_meta[
                        order_count, 1
                    ] = event_index

                    order_meta[
                        order_count, 2
                    ] = ACTION_SELL

                    order_values[
                        order_count
                    ] = quantity

                order_count += 1

                (
                    status,
                    cash,
                    position,
                    fee,
                    tax,
                ) = execute_order(
                    cash,
                    position,
                    ACTION_SELL,
                    quantity,
                    price,
                    commission_rate,
                    sell_tax_rate,
                    float_state,
                    int_state,
                    lot_quantities,
                    lot_costs,
                )

                if status == STATUS_SUCCESS:

                    if event_year_slots is not None:
                        year_trade_counts[event_year_slots[event_index]] += 1
                    if record_details:

                        fill_meta[
                            fill_count, 0
                        ] = order_id

                        fill_meta[
                            fill_count, 1
                        ] = event_index

                        fill_meta[
                            fill_count, 2
                        ] = ACTION_SELL

                        fill_values[
                            fill_count, 0
                        ] = quantity

                        fill_values[
                            fill_count, 1
                        ] = price

                        fill_values[
                            fill_count, 2
                        ] = fee

                        fill_values[
                            fill_count, 3
                        ] = tax

                    fill_count += 1

                else:

                    if record_details:

                        rejection_meta[
                            rejection_count, 0
                        ] = order_id

                        rejection_meta[
                            rejection_count, 1
                        ] = event_index

                        rejection_meta[
                            rejection_count, 2
                        ] = status

                    rejection_count += 1

            continue

        # ==================================
        # Publication event
        # ==================================

        if not decision_mask[event_index]:
            continue

        visible_row = valuation_rows[
            event_index
        ]

        if visible_row < 0:
            continue

        action, quantity = (
            resolve_indicator_signal(
                visible_row,
                position,
                entry_signals,
                exit_signals,
                order_quantities,
                valid_signals,
            )
        )

        # ==================================
        # Create pending order
        # ==================================

        if action != ACTION_HOLD:

            order_id = order_count + 1

            if pending_tail >= capacity:
                raise OverflowError(
                    "Pending order capacity exceeded."
                )

            pending_ids[
                pending_tail
            ] = order_id

            pending_actions[
                pending_tail
            ] = action

            pending_quantities[
                pending_tail
            ] = quantity

            pending_times[
                pending_tail
            ] = event_time

            pending_tail += 1

            if record_details:

                order_meta[
                    order_count, 0
                ] = order_id

                order_meta[
                    order_count, 1
                ] = event_index

                order_meta[
                    order_count, 2
                ] = action

                order_values[
                    order_count
                ] = quantity

            order_count += 1

        # ==================================
        # Mark-to-market valuation
        # ==================================

        equity = calculate_position_equity(
            cash,
            position,
            close_prices[visible_row],
        )

        # Low-cost performance metrics are always calculated.

        if event_year_slots is not None:
            year_observed[event_year_slots[event_index]] = True

        update_equity(
            float_state,
            int_state,
            event_time,
            valuation_days[event_index],
            equity,
        )

        if record_details:

            equity_events[
                equity_count
            ] = event_index

            equity_values[
                equity_count, 0
            ] = cash

            equity_values[
                equity_count, 1
            ] = equity

        equity_count += 1

    # ======================================
    # Final state
    # ======================================

    pending_order_count = (
        pending_tail - pending_head
    )

    if record_details:

        remaining_ids = pending_ids[
            pending_head:pending_tail
        ].copy()

        order_meta = order_meta[
            :order_count
        ].copy()

        order_values = order_values[
            :order_count
        ].copy()

        fill_meta = fill_meta[
            :fill_count
        ].copy()

        fill_values = fill_values[
            :fill_count
        ].copy()

        rejection_meta = rejection_meta[
            :rejection_count
        ].copy()

        equity_events = equity_events[
            :equity_count
        ].copy()

        equity_values = equity_values[
            :equity_count
        ].copy()

    else:

        remaining_ids = np.empty(
            0,
            dtype=np.int64,
        )

    return (
        cash,
        position,
        order_count,
        fill_count,
        rejection_count,
        pending_order_count,
        order_meta,
        order_values,
        fill_meta,
        fill_values,
        rejection_meta,
        remaining_ids,
        equity_events,
        equity_values,
    )


# ==========================================
# Public result container
# ==========================================

@dataclass(frozen=True, slots=True)
class NumericalBacktestResult:

    result_mode: str

    performance: dict

    final_cash: float

    final_positions: dict

    order_count: int

    fill_count: int

    rejection_count: int

    pending_order_count: int

    details: dict | None
    indicator_data: dict | None = field(default=None, compare=False, repr=False)

    @property
    def has_details(self) -> bool:

        return self.details is not None


# ==========================================
# Public execution interface
# ==========================================

def run_numerical_backtest(
    market_data: NumericalMarketData,
    signals: NumericalStrategySignals,
    initial_cash,
    commission_rate=0.0,
    sell_tax_rate=0.0,
    *,
    result_mode="summary",
    annual_sessions=252,
    risk_free_rate=0.0,
    kernel_backend="numpy",
):
    """Prepare numerical state and execute the event kernel."""

    if not isinstance(
        market_data,
        NumericalMarketData,
    ):
        raise TypeError(
            "Invalid numerical market data."
        )

    if not isinstance(
        signals,
        NumericalStrategySignals,
    ):
        raise TypeError(
            "Invalid numerical strategy signals."
        )

    if result_mode not in (
        "full",
        "summary",
    ):
        raise ValueError(
            "Invalid result mode."
        )

    if not market_data.supports_prefix_history:
        raise NotImplementedError(
            "Numerical strategy execution currently "
            "requires chronological publications."
        )

    if signals.bar_count != market_data.bar_count:
        raise ValueError(
            "Signal and market bar counts differ."
        )

    initial_cash = float(initial_cash)
    commission_rate = float(commission_rate)
    sell_tax_rate = float(sell_tax_rate)

    if (
        not np.isfinite(initial_cash)
        or initial_cash <= 0.0
    ):
        raise ValueError(
            "Initial cash must be positive and finite."
        )

    if (
        not np.isfinite(commission_rate)
        or not 0.0 <= commission_rate < 1.0
    ):
        raise ValueError(
            "Invalid commission rate."
        )

    if (
        not np.isfinite(sell_tax_rate)
        or not 0.0 <= sell_tax_rate < 1.0
    ):
        raise ValueError(
            "Invalid sell tax rate."
        )

    # Sufficient FIFO capacity even when multiple
    # BUY orders accumulate before the next opening.

    with profile_stage("performance_initialization"):

        (
            float_state,
            int_state,
            lot_quantities,
            lot_costs,
        ) = initialize_performance(
            initial_cash,
            annual_sessions=annual_sessions,
            risk_free_rate=risk_free_rate,
            fifo_capacity=market_data.bar_count + 1,
        )

    record_details = (
        result_mode == "full"
    )
    # UTC timestamps, Taipei calendar years (no daylight saving in supported period).
    local_times = (market_data.event_times + np.int64(8 * 3600 * 10**9)).astype("datetime64[ns]")
    _, event_year_slots = np.unique(local_times.astype("datetime64[Y]"), return_inverse=True)
    year_count = int(event_year_slots.max()) + 1 if len(event_year_slots) else 0
    year_trade_counts = np.zeros(year_count, dtype=np.int64)
    year_observed = np.zeros(year_count, dtype=np.bool_)

    if kernel_backend == "numpy":

        kernel = numerical_backtest_kernel

    elif kernel_backend == "numba":

        from backend.backtest.numerical.numerical_jit import (
            get_numba_backtest_kernel,
            get_jit_cache_counters,
            jit_initialization_guard,
        )

        with profile_stage("jit_dispatcher_access"):

            kernel = (
                get_numba_backtest_kernel()
            )

    else:

        raise ValueError(
            f"Unsupported kernel backend: "
            f"{kernel_backend!r}"
        )

    initialization_guard = (
        jit_initialization_guard(kernel)
        if kernel_backend == "numba"
        else nullcontext()
    )

    with initialization_guard:

        first_jit_call = (
            kernel_backend == "numba"
            and not kernel.nopython_signatures
        )

        jit_cache_before = None

        if first_jit_call:

            profile_count("jit_first_calls")

            jit_cache_before = (
                get_jit_cache_counters(
                    kernel
                )
            )

        with profile_stage("numerical_kernel"), (
            profile_stage("jit_first_call")
            if first_jit_call
            else nullcontext()
        ):

            (
                cash,
                position,
                order_count,
                fill_count,
                rejection_count,
                pending_order_count,
                order_meta,
                order_values,
                fill_meta,
                fill_values,
                rejection_meta,
                remaining_ids,
                equity_events,
                equity_values,
            ) = kernel(
                market_data.event_times,
                market_data.event_kinds,
                market_data.event_rows,
                market_data.decision_mask,
                market_data.valuation_rows,
                market_data.valuation_days,
                market_data.open_prices,
                market_data.close_prices,
                signals.entry_signals,
                signals.exit_signals,
                signals.order_quantities,
                signals.valid_signals,
                market_data.terminal_open_at,
                signals.liquidate_at_final_open,
                initial_cash,
                commission_rate,
                sell_tax_rate,
                float_state,
                int_state,
                lot_quantities,
                lot_costs,
                record_details,
                event_year_slots,
                year_trade_counts,
                year_observed,
                signals.buy_cash_ratio,
                signals.sell_position_ratio,
                signals.sizing_mode, signals.sizing_buy, signals.sizing_sell, signals.sizing_value, signals.sizing_basis,
            )

        if jit_cache_before is not None:

            jit_cache_after = (
                get_jit_cache_counters(
                    kernel
                )
            )

            hit_delta = (
                jit_cache_after["hits"]
                - jit_cache_before["hits"]
            )

            miss_delta = (
                jit_cache_after["misses"]
                - jit_cache_before["misses"]
            )

            if hit_delta > 0:

                profile_count(
                    "jit_disk_cache_hit",
                    hit_delta,
                )

            if miss_delta > 0:

                profile_count(
                    "jit_disk_cache_miss",
                    miss_delta,
                )

    with profile_stage("performance_finalization"):

        performance = build_performance_summary(
            float_state,
            int_state,
            market_data.instrument_id,
        )

    annual_counts = year_trade_counts[year_observed | (year_trade_counts > 0)]
    performance["annual_trade_count_mean"] = float(annual_counts.mean()) if len(annual_counts) else None
    performance["annual_trade_count_median"] = float(np.median(annual_counts)) if len(annual_counts) else None

    details = None

    if record_details:

        details = {
            "order_meta": order_meta,
            "order_quantities": order_values,
            "fill_meta": fill_meta,
            "fill_values": fill_values,
            "rejection_meta": rejection_meta,
            "pending_order_ids": remaining_ids,
            "equity_events": equity_events,
            "equity_values": equity_values,
        }

    return NumericalBacktestResult(
        result_mode=result_mode,
        performance=performance,
        final_cash=float(cash),
        final_positions=(
            {
                market_data.instrument_id:
                    float(position)
            }
            if position > 0.0
            else {}
        ),
        order_count=int(order_count),
        fill_count=int(fill_count),
        rejection_count=int(rejection_count),
        pending_order_count=int(
            pending_order_count
        ),
        details=details,
        indicator_data=(snapshot(signals.indicator_columns, market_data.timestamp,
                                 market_data.available_at) if record_details else None),
    )


# ==========================================
# Debug interface
# ==========================================

def get_numerical_backtest_info():
    """Describe numerical backtest capabilities.

    @debug
    """

    return {
        "module": "numerical_backtest",
        "version": __version__,
        "event_driven": True,
        "single_instrument": True,
        "long_only": True,
        "full_fill_only": True,
        "opening_before_publication": True,
        "strictly_later_open_execution": True,
        "pending_order_queue": True,
        "terminal_liquidation": True,
        "streaming_performance": True,
        "result_modes": [
            "full",
            "summary",
        ],
        "cash_dtype": "float64",
        "timestamp_dtype": "int64",
        "jit_ready_design": True,
        "jit_compiled": False,
        "supported_kernel_backends": [
            "numpy",
            "numba",
        ],
        "optional_jit": True,
        "jit_disk_cache_supported": True,
        "jit_disk_cache_profiling": True,
        "jit_first_call_synchronization": True,
        "warm_kernel_parallel_execution": True,
        "independent_task_execution_state": True,
        "default_kernel_backend": "numpy",
        "decimal_equivalence_verified": False,
        "integrated_with_backtest_runner": False,
    }
