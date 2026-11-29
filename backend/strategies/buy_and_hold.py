"""Built-in Buy and Hold benchmark strategy for Backtest_v4."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from backend.strategies.strategy_contract import (
    SignalAction,
    StrategyContext,
    StrategySignal,
)

__version__ = "1.0.0"

class BuyAndHold:
    """Buy once, then liquidate at the final session opening.

    Terminal liquidation is handled by BacktestRunner.
    It does not depend on the final bar's closing price.
    """

    liquidate_at_final_open = True

    def __init__(self, quantity: int) -> None:
        if type(quantity) is not int or quantity <= 0:
            raise ValueError(
                "BuyAndHold quantity must be a positive integer."
            )

        self.quantity = Decimal(quantity)

    def on_bar(
        self,
        context: StrategyContext,
    ) -> StrategySignal | None:
        if len(context.history) != 1:
            return None

        return StrategySignal(
            instrument_id=context.instrument_id,
            decision_time=context.as_of,
            action=SignalAction.BUY,
            quantity=self.quantity,
            reason="BuyAndHold benchmark initial purchase",
        )
