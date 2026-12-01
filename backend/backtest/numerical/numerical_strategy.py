
"""Numerical strategy signal interface for Backtest_v4.

Separates strategy conditions from portfolio-dependent
order decisions and execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_HOLD,
    ACTION_BUY,
    ACTION_SELL,
)


__version__ = "1.0.0"


# ==========================================
# Array preparation
# ==========================================

def _boolean_array(values, name):

    array = np.asarray(values)

    if array.ndim != 1:
        raise ValueError(
            f"{name} must be one-dimensional."
        )

    if array.dtype.kind != "b":
        raise TypeError(
            f"{name} must contain boolean values."
        )

    result = np.array(
        array,
        dtype=np.bool_,
        order="C",
        copy=True,
    )

    result.setflags(write=False)

    return result


def _quantity_array(values, length):

    raw = np.asarray(values)

    if raw.dtype.kind == "b":
        raise TypeError(
            "Quantity cannot be boolean."
        )

    if raw.ndim == 0:

        result = np.full(
            length,
            float(raw),
            dtype=np.float64,
        )

    elif raw.ndim == 1:

        if len(raw) != length:
            raise ValueError(
                "Quantity array length mismatch."
            )

        result = np.array(
            raw,
            dtype=np.float64,
            order="C",
            copy=True,
        )

    else:

        raise ValueError(
            "Invalid quantity dimensions."
        )

    if not np.isfinite(result).all():
        raise ValueError(
            "Quantity must be finite."
        )

    if np.any(result <= 0.0):
        raise ValueError(
            "Quantity must be positive."
        )

    result.setflags(write=False)

    return result


# ==========================================
# Numerical strategy signal container
# ==========================================

@dataclass(frozen=True, slots=True)
class NumericalStrategySignals:

    entry_signals: np.ndarray

    exit_signals: np.ndarray

    order_quantities: np.ndarray

    valid_signals: np.ndarray

    liquidate_at_final_open: bool = False
    buy_cash_ratio: float = 0.0
    sell_position_ratio: float = 0.0
    indicator_columns: dict | None = field(default=None, compare=False, repr=False)
    sizing_mode: int = 0
    sizing_buy: bool = False
    sizing_sell: bool = False
    sizing_value: float = 0.0
    sizing_basis: int = 0

    @property
    def bar_count(self) -> int:

        return len(self.entry_signals)

    @property
    def memory_bytes(self) -> int:

        return (
            self.entry_signals.nbytes
            + self.exit_signals.nbytes
            + self.order_quantities.nbytes
            + self.valid_signals.nbytes
        )


# ==========================================
# Signal construction
# ==========================================

def create_numerical_signals(
    entry_signals,
    exit_signals,
    quantity,
    *,
    valid_signals=None,
    liquidate_at_final_open=False,
    indicator_columns=None,
):
    """Create validated numerical strategy signals.

    Signals must align with the sorted market bar rows.

    Conditions represent hypothetical entry or exit
    decisions, not actual executed trades.
    """

    entries = _boolean_array(
        entry_signals,
        "entry_signals",
    )

    exits = _boolean_array(
        exit_signals,
        "exit_signals",
    )

    length = len(entries)

    if length == 0:
        raise ValueError(
            "Signal arrays cannot be empty."
        )

    if len(exits) != length:
        raise ValueError(
            "Entry and exit lengths differ."
        )

    quantities = _quantity_array(
        quantity,
        length,
    )

    if valid_signals is None:

        valid = np.ones(
            length,
            dtype=np.bool_,
        )

        valid.setflags(write=False)

    else:

        valid = _boolean_array(
            valid_signals,
            "valid_signals",
        )

        if len(valid) != length:
            raise ValueError(
                "Validity array length mismatch."
            )

    if type(liquidate_at_final_open) is not bool:
        raise TypeError(
            "Liquidation flag must be boolean."
        )

    return NumericalStrategySignals(
        entry_signals=entries,
        exit_signals=exits,
        order_quantities=quantities,
        valid_signals=valid,
        indicator_columns=indicator_columns,
        liquidate_at_final_open=(
            liquidate_at_final_open
        ),
    )


# ==========================================
# Common signal kernels
# ==========================================

def crossover_above(left, right):
    """Detect crossing from <= to >."""

    length = len(left)

    if len(right) != length:
        raise ValueError("Array length mismatch.")

    result = np.zeros(
        length,
        dtype=np.bool_,
    )

    for index in range(1, length):

        previous_left = left[index - 1]
        previous_right = right[index - 1]

        current_left = left[index]
        current_right = right[index]

        if not (
            np.isfinite(previous_left)
            and np.isfinite(previous_right)
            and np.isfinite(current_left)
            and np.isfinite(current_right)
        ):
            continue

        result[index] = (
            previous_left <= previous_right
            and current_left > current_right
        )

    return result


def crossover_below(left, right):
    """Detect crossing from >= to <."""

    length = len(left)

    if len(right) != length:
        raise ValueError("Array length mismatch.")

    result = np.zeros(
        length,
        dtype=np.bool_,
    )

    for index in range(1, length):

        previous_left = left[index - 1]
        previous_right = right[index - 1]

        current_left = left[index]
        current_right = right[index]

        if not (
            np.isfinite(previous_left)
            and np.isfinite(previous_right)
            and np.isfinite(current_left)
            and np.isfinite(current_right)
        ):
            continue

        result[index] = (
            previous_left >= previous_right
            and current_left < current_right
        )

    return result


def crossover_above_level(values, level):
    """Detect upward crossing of a constant level."""

    result = np.zeros(
        len(values),
        dtype=np.bool_,
    )

    for index in range(1, len(values)):

        previous = values[index - 1]
        current = values[index]

        if not (
            np.isfinite(previous)
            and np.isfinite(current)
            and np.isfinite(level)
        ):
            continue

        result[index] = (
            previous <= level
            and current > level
        )

    return result


def crossover_below_level(values, level):
    """Detect downward crossing of a constant level."""

    result = np.zeros(
        len(values),
        dtype=np.bool_,
    )

    for index in range(1, len(values)):

        previous = values[index - 1]
        current = values[index]

        if not (
            np.isfinite(previous)
            and np.isfinite(current)
            and np.isfinite(level)
        ):
            continue

        result[index] = (
            previous >= level
            and current < level
        )

    return result


# ==========================================
# Position-dependent decision kernel
# ==========================================

def resolve_indicator_signal(
    row_index,
    position,
    entry_signals,
    exit_signals,
    order_quantities,
    valid_signals,
):
    """Resolve one strategy decision.

    Matches the current IndicatorStrategy convention:

    - Flat position: evaluate entry condition.
    - Long position: evaluate exit condition.
    - Exit closes the entire current position.

    Does not execute orders or reserve cash.
    """

    if (
        row_index < 0
        or row_index >= len(entry_signals)
    ):
        raise IndexError(
            "Signal row index out of range."
        )

    if (
        not np.isfinite(position)
        or position < 0.0
    ):
        raise ValueError(
            "Invalid position."
        )

    if not valid_signals[row_index]:

        return ACTION_HOLD, 0.0

    if position == 0.0:

        if entry_signals[row_index]:

            return (
                ACTION_BUY,
                order_quantities[row_index],
            )

    elif position > 0.0:

        if exit_signals[row_index]:

            return (
                ACTION_SELL,
                position,
            )

    return ACTION_HOLD, 0.0


# ==========================================
# Strategy compatibility
# ==========================================

def supports_numerical_signals(strategy):
    """Check explicit numerical interface support.

    Numerical compatibility must be explicitly
    implemented by the strategy.
    """

    return callable(
        getattr(
            strategy,
            "prepare_numerical_signals",
            None,
        )
    )


def prepare_strategy_signals(
    strategy,
    history,
    market_data,
):
    """Prepare signals through an explicit strategy hook.

    Strategies without a compatible numerical hook
    must continue using the Python backtest backend.
    """

    if not market_data.supports_prefix_history:
        raise NotImplementedError(
            "Numerical signals currently require "
            "chronological publication history."
        )

    if len(history) != market_data.bar_count:
        raise ValueError(
            "History and numerical market data mismatch."
        )

    prepare = getattr(
        strategy,
        "prepare_numerical_signals",
        None,
    )

    if not callable(prepare):
        raise NotImplementedError(
            "Strategy has no numerical signal interface."
        )

    signals = prepare(history)

    if not isinstance(
        signals,
        NumericalStrategySignals,
    ):
        raise TypeError(
            "Invalid numerical strategy result."
        )

    if signals.bar_count != market_data.bar_count:
        raise ValueError(
            "Strategy signals do not align with market data."
        )

    return signals


# ==========================================
# Debug interface
# ==========================================

def get_numerical_strategy_info():
    """Describe numerical strategy capabilities.

    @debug
    """

    return {
        "module": "numerical_strategy",
        "version": __version__,
        "entry_dtype": "bool",
        "exit_dtype": "bool",
        "quantity_dtype": "float64",
        "validity_dtype": "bool",
        "signals_per_bar_bytes": 11,
        "entry_exit_separated": True,
        "position_dependent_decision": True,
        "explicit_strategy_opt_in": True,
        "requires_prefix_history": True,
        "full_position_exit": True,
        "supports_terminal_liquidation": True,
        "executes_orders": False,
        "jit_ready_design": True,
        "jit_compiled": False,
        "common_signal_kernels": [
            "crossover_above",
            "crossover_below",
            "crossover_above_level",
            "crossover_below_level",
        ],
    }
