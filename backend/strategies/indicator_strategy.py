"""Adapt indicator strategies to the event-driven backtest contract."""

from decimal import Decimal

import pandas as pd

from backend.strategies.strategy_contract import (
    SignalAction,
    StrategyContext,
    StrategySignal,
)

class IndicatorStrategy:

    def __init__(self, strategy, quantity: int):
        self.strategy = strategy
        self.quantity = Decimal(quantity)

        self._prepared_indicators = None

    @staticmethod
    def _normalize_history(
        history: pd.DataFrame,
    ) -> pd.DataFrame:

        return history.rename(columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
        })

    def prepare_backtest_history(
        self,
        history: pd.DataFrame | None,
    ) -> None:
        """Prepare the complete indicator series once."""

        self._prepared_indicators = None

        if history is None or history.empty:
            return

        normalized = self._normalize_history(history)

        indicators = self.strategy.generate_indicators(
            normalized
        )

        if not isinstance(indicators, pd.DataFrame):
            raise TypeError(
                "generate_indicators must return a DataFrame."
            )

        # Fall back to the original calculation path
        # if the output changes the original row alignment.

        if not indicators.index.equals(history.index):
            return

        self._prepared_indicators = indicators

    def get_prepared_indicators(self):
        """Expose the actual precomputed series without rerunning the strategy."""
        return self._prepared_indicators

    def _get_indicators(
        self,
        history: pd.DataFrame,
    ) -> pd.DataFrame:

        if self._prepared_indicators is not None:

            visible_count = len(history)

            if visible_count <= len(
                self._prepared_indicators
            ):
                return self._prepared_indicators.iloc[
                    :visible_count
                ]

        # Original calculation path.

        normalized = self._normalize_history(history)

        return self.strategy.generate_indicators(
            normalized
        )

    def on_bar(
        self,
        context: StrategyContext,
    ) -> StrategySignal | None:

        indicators = self._get_indicators(
            context.history
        )

        index = len(indicators) - 1

        if index < 0:
            return None

        if (
            context.position == 0
            and self.strategy.check_entry_signal(
                indicators,
                index,
            )
        ):

            action = SignalAction.BUY
            quantity = self.quantity
            reason = self.strategy.name

        elif context.position > 0:

            exit_signal, reason = (
                self.strategy.check_exit_signal(
                    indicators,
                    index,
                    {},
                )
            )

            if not exit_signal:
                return None

            action = SignalAction.SELL
            quantity = context.position

        else:
            return None

        return StrategySignal(
            context.instrument_id,
            context.as_of,
            action,
            quantity,
            reason,
        )
