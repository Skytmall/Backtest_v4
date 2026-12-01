
"""Numerical strategy adapter for Backtest_v4.

Convert existing indicator strategies into numerical signals
without modifying their original implementations.
"""

from __future__ import annotations

from backend.backtest.backtest_profiler import (
    profile_stage,
    profile_count,
)

from dataclasses import dataclass
from backend.backtest.indicator_snapshot import calculated_columns
from typing import Callable

import numpy as np
import pandas as pd

from backend.strategies.indicator_strategy import (
    IndicatorStrategy,
)

from backend.strategies.indicator_strategy_contract import (
    crossover_conditions,
    validated_signal_arrays,
)

from backend.backtest.numerical.numerical_strategy import (
    NumericalStrategySignals,
    create_numerical_signals,
)

from backend.backtest.numerical.numerical_market_data import (
    PreparedMarketContext,
)

from backend.backtest.numerical.numerical_field_view import (
    NumericalFieldView,
)

from backend.strategies.ma_strategy import MAStrategy
from backend.strategies.kd_strategy import KDStrategy
from backend.strategies.kd_weekly_strategy import WeeklyKDStrategy
from backend.strategies.macd_strategy import MACDStrategy
from backend.strategies.rsi_strategy import RSIStrategy


__version__ = "1.3.0"


# ==========================================
# Exceptions
# ==========================================

class UnsupportedNumericalStrategy(
    NotImplementedError
):
    """Strategy cannot safely use numerical execution."""


# ==========================================
# External adapter contract
# ==========================================

@dataclass(frozen=True, slots=True)
class StrategyAdapterSpec:

    strategy_class: type

    signal_generator: Callable

    prefix_safe: bool = False

    numerical_fields_supported: bool = False


# ==========================================
# Shared indicator conversion
# ==========================================

def _indicator_array(
    indicators,
    column,
):

    if column not in indicators.columns:
        raise ValueError(
            f"Missing indicator column: {column}"
        )

    if isinstance(
        indicators,
        NumericalFieldView,
    ):

        return np.asarray(
            indicators[column],
            dtype=np.float64,
        )

    return indicators[column].to_numpy(
        dtype=np.float64,
    )


# ==========================================
# MA numerical signals
# ==========================================

def generate_ma_signals(
    strategy,
    indicators,
):

    short = _indicator_array(
        indicators,
        "MA_SHORT",
    )

    long = _indicator_array(
        indicators,
        "MA_LONG",
    )

    return crossover_conditions(
        short,
        long,
    )


# ==========================================
# KD numerical signals
# ==========================================

def generate_kd_signals(
    strategy,
    indicators,
):

    oversold = float(strategy.oversold)
    overbought = float(strategy.overbought)

    k = _indicator_array(
        indicators,
        "K",
    )

    d = _indicator_array(
        indicators,
        "D",
    )

    entries, exits = crossover_conditions(
        k,
        d,
    )

    # Preserve the original strategy's use
    # of previous-period K and D values.

    previous_minimum = np.minimum(
        k[:-1],
        d[:-1],
    )

    previous_maximum = np.maximum(
        k[:-1],
        d[:-1],
    )

    entries[1:] &= (
        previous_minimum < oversold
    )

    exits[1:] &= (
        previous_maximum > overbought
    )

    return entries, exits


# ==========================================
# MACD numerical signals
# ==========================================

def generate_macd_signals(
    strategy,
    indicators,
):

    dif = _indicator_array(
        indicators,
        "DIF",
    )

    dea = _indicator_array(
        indicators,
        "DEA",
    )

    return crossover_conditions(
        dif,
        dea,
    )


# ==========================================
# RSI numerical signals
# ==========================================

def generate_rsi_signals(
    strategy,
    indicators,
):

    oversold = float(strategy.oversold)
    overbought = float(strategy.overbought)

    values = _indicator_array(
        indicators,
        "RSI",
    )

    entries = np.zeros(
        len(values),
        dtype=np.bool_,
    )

    exits = np.zeros(
        len(values),
        dtype=np.bool_,
    )

    previous = values[:-1]
    current = values[1:]

    valid = (
        ~np.isnan(previous)
        & ~np.isnan(current)
    )

    entries[1:] = (
        valid
        & (previous <= oversold)
        & (current > oversold)
    )

    exits[1:] = (
        valid
        & (previous >= overbought)
        & (current < overbought)
    )

    return entries, exits


# ==========================================
# External adapter registry
# ==========================================

_ADAPTERS = {}


def register_strategy_adapter(
    strategy_class,
    signal_generator,
    *,
    prefix_safe=False,
    numerical_fields_supported=False,
):
    """Register an external numerical adapter."""

    if not isinstance(strategy_class, type):
        raise TypeError(
            "Expected a strategy class."
        )

    if not callable(signal_generator):
        raise TypeError(
            "Signal generator must be callable."
        )

    if type(prefix_safe) is not bool:
        raise TypeError(
            "prefix_safe must be boolean."
        )

    if type(numerical_fields_supported) is not bool:
        raise TypeError(
            "numerical_fields_supported must be boolean."
        )

    spec = StrategyAdapterSpec(
        strategy_class=strategy_class,
        signal_generator=signal_generator,
        prefix_safe=prefix_safe,
        numerical_fields_supported=(
            numerical_fields_supported
        ),
    )

    existing = _ADAPTERS.get(
        strategy_class
    )

    if existing is not None:

        if existing == spec:
            return

        raise ValueError(
            "Conflicting strategy adapter."
        )

    _ADAPTERS[strategy_class] = spec


register_strategy_adapter(
    MAStrategy,
    generate_ma_signals,
    prefix_safe=True,
    numerical_fields_supported=True,
)

register_strategy_adapter(
    KDStrategy,
    generate_kd_signals,
    prefix_safe=True,
    numerical_fields_supported=True,
)

register_strategy_adapter(
    WeeklyKDStrategy,
    generate_kd_signals,
    prefix_safe=True,
    numerical_fields_supported=False,
)

register_strategy_adapter(
    MACDStrategy,
    generate_macd_signals,
    prefix_safe=True,
    numerical_fields_supported=True,
)

register_strategy_adapter(
    RSIStrategy,
    generate_rsi_signals,
    prefix_safe=True,
    numerical_fields_supported=True,
)


# ==========================================
# Compatibility detection
# ==========================================

def _get_adapter(strategy):

    # Exact type matching prevents a subclass
    # with modified trading rules from silently
    # inheriting an incompatible fast adapter.

    return _ADAPTERS.get(
        type(strategy)
    )


def supports_indicator_adapter(
    strategy,
):
    """Check indicator numerical compatibility."""

    # Only the known wrapper contract is supported.
    # Custom wrappers may have different order logic.

    if type(strategy) is not IndicatorStrategy:
        return False

    underlying = strategy.strategy

    native_generator = getattr(
        underlying,
        "generate_signal_arrays",
        None,
    )

    if (
        callable(native_generator)
        and getattr(
            underlying,
            "prefix_safe",
            False,
        ) is True
    ):
        return True

    adapter = _get_adapter(
        underlying
    )

    return (
        adapter is not None
        and adapter.prefix_safe
    )


def supports_zero_copy_indicator_adapter(
    strategy,
):

    if not supports_indicator_adapter(strategy):
        return False

    underlying = strategy.strategy

    if not callable(
        getattr(
            underlying,
            "generate_factor_requests",
            None,
        )
    ):
        return False

    native_generator = getattr(
        underlying,
        "generate_signal_arrays",
        None,
    )

    if (
        callable(native_generator)
        and getattr(
            underlying,
            "prefix_safe",
            False,
        ) is True
    ):

        return (
            getattr(
                underlying,
                "numerical_fields_supported",
                False,
            ) is True
        )

    adapter = _get_adapter(
        underlying
    )

    return (
        adapter is not None
        and adapter.prefix_safe
        and adapter.numerical_fields_supported
    )


# ==========================================
# Indicator preparation
# ==========================================

def _prepare_indicators(
    strategy,
    history,
    *,
    factors=None,
):

    normalized = history.rename(
        columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
        }
    )

    cached_generator = getattr(
        strategy,
        "generate_cached_indicators",
        None,
    )

    if (
        factors is not None
        and callable(cached_generator)
    ):

        profile_count("factor_strategy_used")

        indicators = cached_generator(
            normalized,
            factors,
        )

    else:

        profile_count("factor_strategy_bypassed")

        indicators = strategy.generate_indicators(
            normalized
        )

    if not isinstance(
        indicators,
        pd.DataFrame,
    ):
        raise TypeError(
            "Expected indicator DataFrame."
        )

    if not indicators.index.equals(
        history.index
    ):
        raise ValueError(
            "Indicator index alignment mismatch."
        )

    return indicators


# ==========================================
# Reference signal preparation
# ==========================================

def generate_reference_signals(
    strategy,
    indicators,
):
    """Generate signals through original methods.

    The original entry and exit methods must
    represent position-independent conditions.
    """

    entry_method = getattr(
        strategy,
        "check_entry_signal",
        None,
    )

    exit_method = getattr(
        strategy,
        "check_exit_signal",
        None,
    )

    if (
        not callable(entry_method)
        or not callable(exit_method)
    ):
        raise UnsupportedNumericalStrategy(
            "Original signal methods unavailable."
        )

    length = len(indicators)

    entries = np.zeros(
        length,
        dtype=np.bool_,
    )

    exits = np.zeros(
        length,
        dtype=np.bool_,
    )

    for index in range(length):

        visible = indicators.iloc[
            :index + 1
        ]

        entries[index] = bool(
            entry_method(
                visible,
                index,
            )
        )

        exit_signal, _ = exit_method(
            visible,
            index,
            {},
        )

        exits[index] = bool(
            exit_signal
        )

    return entries, exits


# ==========================================
# Signal output validation
# ==========================================

def _validate_arrays(
    entries,
    exits,
    expected_length,
):

    result = []

    for values in (
        entries,
        exits,
    ):

        array = np.asarray(
            values
        )

        if array.ndim != 1:
            raise ValueError(
                "Signal array must be one-dimensional."
            )

        if len(array) != expected_length:
            raise ValueError(
                "Signal array length mismatch."
            )

        if array.dtype.kind != "b":
            raise TypeError(
                "Signal array must be boolean."
            )

        result.append(array)

    return result[0], result[1]


# ==========================================
# Fast signal preparation
# ==========================================

def generate_fast_signals(
    strategy,
    indicators,
):

    native_generator = getattr(
        strategy,
        "generate_signal_arrays",
        None,
    )

    # New strategies can provide their own
    # numerical interface directly.

    if (
        callable(native_generator)
        and getattr(
            strategy,
            "prefix_safe",
            False,
        ) is True
    ):

        return validated_signal_arrays(
            strategy,
            indicators,
        )

    # Existing strategies use external adapters.

    adapter = _get_adapter(
        strategy
    )

    if (
        adapter is None
        or not adapter.prefix_safe
    ):
        raise UnsupportedNumericalStrategy(
            "No compatible numerical adapter."
        )

    entries, exits = (
        adapter.signal_generator(
            strategy,
            indicators,
        )
    )

    return _validate_arrays(
        entries,
        exits,
        len(indicators),
    )


# ==========================================
# Signal equivalence verification
# ==========================================

def compare_signal_arrays(
    reference_entries,
    reference_exits,
    fast_entries,
    fast_exits,
):

    entry_mismatches = np.flatnonzero(
        reference_entries != fast_entries
    )

    exit_mismatches = np.flatnonzero(
        reference_exits != fast_exits
    )

    return {
        "consistent": (
            len(entry_mismatches) == 0
            and len(exit_mismatches) == 0
        ),

        "entry_mismatch_count":
            int(len(entry_mismatches)),

        "exit_mismatch_count":
            int(len(exit_mismatches)),

        "entry_mismatch_rows":
            entry_mismatches.tolist(),

        "exit_mismatch_rows":
            exit_mismatches.tolist(),
    }


# ==========================================
# Public adapter interface
# ==========================================

def _adapt_zero_copy_indicator_strategy(
    strategy,
    prepared_context,
    market_data,
):

    if not supports_zero_copy_indicator_adapter(
        strategy
    ):

        raise UnsupportedNumericalStrategy(
            "Strategy does not support zero-copy fields."
        )

    underlying = strategy.strategy

    factors = prepared_context.get_factor_engine(
        market_data
    )

    with profile_stage("indicator_calculation"):

        requests = (
            underlying.generate_factor_requests(
                factors
            )
        )

        indicators = (
            prepared_context.get_factor_fields(
                market_data,
                requests,
            )
        )

    if len(indicators) != market_data.bar_count:

        raise ValueError(
            "Indicator length mismatch."
        )

    profile_count("factor_strategy_used")
    profile_count("history_zero_copy_used")
    profile_count("prepared_market_reuse")

    with profile_stage("fast_signal_generation"):

        with profile_stage(
            "zero_copy_signal_generation"
        ):

            entries, exits = generate_fast_signals(
                underlying,
                indicators,
            )

    with profile_stage(
        "signal_array_preparation"
    ):

        return create_numerical_signals(
            entry_signals=entries,
            exit_signals=exits,
            quantity=strategy.quantity,
            indicator_columns={name: _indicator_array(indicators, name) for name in requests},
            liquidate_at_final_open=(
                getattr(
                    strategy,
                    "liquidate_at_final_open",
                    False,
                ) is True
            ),
        )

def adapt_indicator_strategy(
    strategy,
    history,
    market_data,
    *,
    mode="fast",
    verify=False,
) -> NumericalStrategySignals:

    """Convert an existing strategy to numerical signals.

    Modes:
        fast:
            Native signal arrays or external fast adapter.

        reference:
            Original entry and exit methods.

    Verification compares both signal-generation paths.
    """

    if mode not in (
        "fast",
        "reference",
    ):
        raise ValueError(
            "Invalid signal preparation mode."
        )

    prepared = (
        type(history) is PreparedMarketContext
    )

    prepared_context = (
        history if prepared else None
    )

    if (
        prepared
        and mode == "fast"
        and not verify
        and market_data.supports_prefix_history
        and supports_zero_copy_indicator_adapter(
            strategy
        )
    ):

        return _adapt_zero_copy_indicator_strategy(
            strategy,
            prepared_context,
            market_data,
        )

    if prepared:

        profile_count(
            "history_copy_fallback"
        )

        history = prepared_context.copy_history(
            market_data
        )

    if not isinstance(
        history,
        pd.DataFrame,
    ):
        raise TypeError(
            "Expected historical DataFrame."
        )

    if history.empty:
        raise ValueError(
            "History cannot be empty."
        )

    if not supports_indicator_adapter(
        strategy
    ):
        raise UnsupportedNumericalStrategy(
            "Incompatible strategy."
        )

    if not market_data.supports_prefix_history:
        raise UnsupportedNumericalStrategy(
            "Chronological publication history required."
        )

    if len(history) != market_data.bar_count:
        raise ValueError(
            "Market data length mismatch."
        )

    # Ensure the history and numerical arrays
    # represent the same sorted timestamps.

    if not prepared:

        with profile_stage("strategy_market_alignment"):

            for column in (
                "open_at",
                "timestamp",
                "available_at",
            ):

                timestamps = pd.DatetimeIndex(
                    history[column]
                )

                if timestamps.tz is None:
                    raise ValueError(
                        "Timezone-aware history required."
                    )

                timestamps = (
                    timestamps.tz_convert("UTC")
                    .as_unit("ns")
                    .asi8
                )

                if not np.array_equal(
                    timestamps,
                    getattr(market_data, column),
                ):
                    raise ValueError(
                        f"Market alignment mismatch: {column}"
                    )

            for column, array in (
                ("open", market_data.open_prices),
                ("close", market_data.close_prices),
            ):

                prices = pd.to_numeric(
                    history[column],
                    errors="raise",
                ).to_numpy(dtype=np.float64)

                if not np.array_equal(prices, array):
                    raise ValueError(
                        f"Market price mismatch: {column}"
                    )

            if "instrument_id" in history.columns:

                if not history["instrument_id"].eq(
                    market_data.instrument_id
                ).fillna(False).all():
                    raise ValueError(
                        "Market instrument mismatch."
                    )

    underlying = strategy.strategy

    factors = None

    if (
        prepared_context is not None
        and mode == "fast"
        and callable(
            getattr(
                underlying,
                "generate_cached_indicators",
                None,
            )
        )
    ):

        factors = prepared_context.get_factor_engine(
            market_data
        )

    with profile_stage("indicator_calculation"):

        indicators = _prepare_indicators(
            underlying,
            history,
            factors=factors,
        )

    reference = None
    fast = None

    if mode == "reference" or verify:

        reference_indicators = indicators

        if factors is not None:

            with profile_stage(
                "reference_indicator_calculation"
            ):

                reference_indicators = _prepare_indicators(
                    underlying,
                    history,
                    factors=None,
                )

            with profile_stage(
                "factor_result_verification"
            ):

                pd.testing.assert_frame_equal(
                    reference_indicators,
                    indicators,
                    check_exact=True,
                )

        with profile_stage("reference_signal_generation"):

            reference = generate_reference_signals(
                underlying,
                reference_indicators,
            )

    if mode == "fast" or verify:

        with profile_stage("fast_signal_generation"):

            fast = generate_fast_signals(
                underlying,
                indicators,
            )

    if verify:

        with profile_stage("signal_verification"):

            report = compare_signal_arrays(
                reference[0],
                reference[1],
                fast[0],
                fast[1],
            )

        if not report["consistent"]:
            raise ValueError(
                f"Signal verification failed: {report}"
            )

    if mode == "reference":
        entries, exits = reference
    else:
        entries, exits = fast

    with profile_stage("signal_array_preparation"):

        return create_numerical_signals(
            entry_signals=entries,
            exit_signals=exits,
            quantity=strategy.quantity,
            indicator_columns=calculated_columns(indicators, history.columns),
            liquidate_at_final_open=(
                getattr(
                    strategy,
                    "liquidate_at_final_open",
                    False,
                ) is True
            ),
        )


# ==========================================
# Debug interface
# ==========================================

def get_numerical_strategy_adapter_info():
    """Describe strategy adapter capabilities.

    @debug
    """

    return {
        "module": "numerical_strategy_adapter",

        "version": __version__,

        "registered_adapters": [
            {
                "strategy": (
                    spec.strategy_class.__name__
                ),
                "generator": (
                    spec.signal_generator.__name__
                ),
                "prefix_safe": (
                    spec.prefix_safe
                ),
                "numerical_fields_supported": (
                    spec.numerical_fields_supported
                ),
            }
            for spec in _ADAPTERS.values()
        ],

        "supports_native_signals": True,

        "supports_reference_signals": True,

        "supports_fast_signals": True,

        "supports_signal_verification": True,

        "requires_prefix_history": True,

        "modifies_original_strategies": False,

        "executes_orders": False,

        "prepared_market_context": True,

        "market_alignment_reuse": True,

        "raw_history_alignment_validation": True,

        "prepared_history_isolation": True,

        "snapshot_factor_cache": True,

        "optional_cached_indicator_generator": True,

        "independent_indicator_verification": True,

        "zero_copy_indicator_adapter": True,

        "explicit_zero_copy_compatibility": True,

        "numerical_field_view_support": True,

        "factor_request_interface": True,

        "history_copy_fallback": True,

        "zero_copy_disabled_during_verification": True,
    }
