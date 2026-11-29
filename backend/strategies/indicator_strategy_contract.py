
"""Shared contract for indicator-based trading strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
import pandas as pd


__version__ = "1.0.0"


@dataclass(frozen=True, slots=True)
class StrategyParameter:

    key: str
    label: str
    kind: str
    default: str
    minimum: str | None = None
    maximum: str | None = None


QUANTITY_PARAMETER = StrategyParameter(
    key="quantity",
    label="交易股數",
    kind="integer",
    default="100",
    minimum="1",
)


def parameter(
    key,
    label,
    default,
    minimum="1",
    maximum=None,
    kind="integer",
):
    return StrategyParameter(
        key,
        label,
        kind,
        default,
        minimum,
        maximum,
    )


class IndicatorStrategyContract(ABC):

    strategy_key = ""
    strategy_label = ""
    strategy_version = "1.0.0"

    description = ""

    parameters: tuple[StrategyParameter, ...] = ()

    eligible_for_annotated_gaps = False

    liquidate_at_final_open = False

    # Strategies must explicitly declare that their
    # indicator and signal calculations are causal.
    prefix_safe = False

    exit_reason = "策略出場訊號"

    @abstractmethod
    def generate_indicators(
        self,
        df: pd.DataFrame,
    ) -> pd.DataFrame:
        raise NotImplementedError

    @abstractmethod
    def generate_signal_arrays(
        self,
        indicators: pd.DataFrame,
    ) -> tuple[np.ndarray, np.ndarray]:
        raise NotImplementedError

    def check_entry_signal(
        self,
        df: pd.DataFrame,
        i: int,
    ) -> bool:

        if i < 0 or i >= len(df):
            return False

        entries, _ = validated_signal_arrays(
            self,
            df.iloc[:i + 1],
        )

        return bool(entries[-1])

    def check_exit_signal(
        self,
        df: pd.DataFrame,
        i: int,
        current_trade: dict,
    ) -> tuple[bool, str]:

        if i < 0 or i >= len(df):
            return False, ""

        _, exits = validated_signal_arrays(
            self,
            df.iloc[:i + 1],
        )

        signal = bool(exits[-1])

        return (
            signal,
            self.exit_reason if signal else "",
        )


def validated_signal_arrays(strategy, indicators):

    entries, exits = (
        strategy.generate_signal_arrays(indicators)
    )

    result = []

    for values in (entries, exits):

        array = np.asarray(values)

        if (
            array.ndim != 1
            or len(array) != len(indicators)
            or array.dtype.kind != "b"
        ):
            raise ValueError(
                "Invalid strategy signal array."
            )

        array = np.array(
            array,
            dtype=np.bool_,
            order="C",
            copy=True,
        )

        array.setflags(write=False)

        result.append(array)

    return result[0], result[1]


def crossover_conditions(left, right):
    """Return upward and downward crossing arrays."""

    left = np.asarray(left, dtype=np.float64)
    right = np.asarray(right, dtype=np.float64)

    if (
        left.ndim != 1
        or right.ndim != 1
        or len(left) != len(right)
    ):
        raise ValueError("Indicator alignment mismatch.")

    entries = np.zeros(
        len(left),
        dtype=np.bool_,
    )

    exits = np.zeros(
        len(left),
        dtype=np.bool_,
    )

    valid = (
        ~np.isnan(left[:-1])
        & ~np.isnan(left[1:])
        & ~np.isnan(right[:-1])
        & ~np.isnan(right[1:])
    )

    entries[1:] = (
        valid
        & (left[:-1] <= right[:-1])
        & (left[1:] > right[1:])
    )

    exits[1:] = (
        valid
        & (left[:-1] >= right[:-1])
        & (left[1:] < right[1:])
    )

    return entries, exits


def get_indicator_strategy_contract_info():
    """Describe the indicator strategy contract.

    @debug
    """

    return {
        "module": "indicator_strategy_contract",
        "version": __version__,
        "required_methods": [
            "generate_indicators",
            "generate_signal_arrays",
        ],
        "parameter_metadata": True,
        "single_source_signal_logic": True,
        "prefix_safe_requires_opt_in": True,
        "legacy_entry_exit_methods": True,
    }
