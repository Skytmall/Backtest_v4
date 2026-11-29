"""Built-in simple strategies using the shared strategy contract."""

from __future__ import annotations

from backend.strategies.strategy_contract import (
    SignalAction,
    StrategyContext,
    StrategySignal,
)

class BasicStrategy:
    """Emit signals from the first two visible history observations."""

    def __init__(self, mode: str, quantity: int) -> None:
        self.mode = mode
        self.quantity = quantity

    def on_bar(
        self,
        context: StrategyContext,
    ) -> StrategySignal | None:
        count = len(context.history)

        if count == 1:
            action = SignalAction.BUY
        elif count == 2 and self.mode == "round_trip":
            action = SignalAction.SELL
        else:
            return None

        return StrategySignal(
            instrument_id=context.instrument_id,
            decision_time=context.as_of,
            action=action,
            quantity=self.quantity,
        )
