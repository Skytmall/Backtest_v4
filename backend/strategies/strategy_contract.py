
"""Strategy contracts for Backtest_v4.

Version: 1.0.0

Responsibilities:
- Define the strategy's point-in-time input.
- Define standardized trading intentions.
- Keep strategy logic independent of order execution and accounting.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Protocol, runtime_checkable

import pandas as pd


__version__ = "1.0.0"


class SignalAction(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass(frozen=True, slots=True)
class StrategyContext:
    """Market information visible to a strategy at one decision time.

    The caller must provide point-in-time filtered history.
    Strategies must treat the DataFrame as read-only.
    """

    instrument_id: str
    as_of: datetime
    history: pd.DataFrame
    position: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        if not self.instrument_id:
            raise ValueError("instrument_id must not be empty.")

        if self.as_of.tzinfo is None or (
            self.as_of.utcoffset() is None
        ):
            raise ValueError("as_of must be timezone-aware.")

        if not isinstance(self.history, pd.DataFrame):
            raise TypeError("history must be a pandas DataFrame.")


@dataclass(frozen=True, slots=True)
class StrategySignal:
    """Trading intention, not an order or an execution.

    Quantity is expressed in shares. Actual execution is determined
    by the order execution module, never by the strategy itself.
    """

    instrument_id: str
    decision_time: datetime
    action: SignalAction
    quantity: Decimal = Decimal("0")
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.instrument_id:
            raise ValueError("instrument_id must not be empty.")

        if (
            self.decision_time.tzinfo is None
            or self.decision_time.utcoffset() is None
        ):
            raise ValueError(
                "decision_time must be timezone-aware."
            )

        if not isinstance(self.action, SignalAction):
            raise TypeError("action must be SignalAction.")

        if isinstance(self.quantity, bool):
            raise TypeError("quantity must be numeric.")

        try:
            quantity = Decimal(str(self.quantity))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Invalid quantity.") from exc

        if not quantity.is_finite() or quantity < 0:
            raise ValueError(
                "quantity must be finite and nonnegative."
            )

        if self.action is SignalAction.HOLD:
            if quantity != 0:
                raise ValueError(
                    "HOLD signal must have zero quantity."
                )
        elif quantity <= 0:
            raise ValueError(
                "BUY and SELL require positive quantity."
            )

        object.__setattr__(self, "quantity", quantity)


@runtime_checkable
class Strategy(Protocol):
    """Interface implemented by a trading strategy."""

    def on_bar(
        self,
        context: StrategyContext,
    ) -> StrategySignal | None:
        """Return a trading intention or None for no action."""
        ...


def validate_strategy_signal(
    context: StrategyContext,
    signal: StrategySignal | None,
) -> StrategySignal | None:
    """Validate a signal against the current decision context."""

    if signal is None:
        return None

    if not isinstance(signal, StrategySignal):
        raise TypeError(
            "Strategy must return StrategySignal or None."
        )

    if signal.instrument_id != context.instrument_id:
        raise ValueError(
            "Signal instrument differs from context."
        )

    if signal.decision_time != context.as_of:
        raise ValueError(
            "Signal time differs from decision time."
        )

    return signal
