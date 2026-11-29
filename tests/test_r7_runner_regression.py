import unittest
from decimal import Decimal

import pandas as pd

from backend.backtest.backtest_runner import BacktestRunner
from backend.strategies.buy_and_hold import BuyAndHold
from backend.strategies.strategy_contract import SignalAction, StrategySignal


class RoundTrip:
    def on_bar(self, context):
        if len(context.history) not in (1, 2):
            return None
        return StrategySignal(instrument_id=context.instrument_id,
            decision_time=context.as_of,
            action=SignalAction.BUY if len(context.history) == 1 else SignalAction.SELL,
            quantity=Decimal("1"))


class RunnerRegression(unittest.TestCase):
    def test_r5_and_round_trip(self):
        rows = []
        for day, opening in ((2, 10), (3, 12), (4, 15)):
            rows.append({"open_at": f"2020-01-{day:02}T01:00:00Z",
                         "timestamp": f"2020-01-{day:02}T05:00:00Z",
                         "available_at": f"2020-01-{day:02}T05:00:00Z",
                         "open": opening, "close": opening, "instrument_id": "TWSE:2330"})
        bars = pd.DataFrame(rows)
        runner = BacktestRunner("100", "0.01", "0.02")
        for strategy in (BuyAndHold(1), RoundTrip()):
            result = runner.run("TWSE:2330", bars, strategy)
            self.assertEqual(len(result.fills), 2)
            self.assertEqual([fill.action for fill in result.fills], [SignalAction.BUY, SignalAction.SELL])
            self.assertEqual(result.final_cash, Decimal("102.43"))
            self.assertFalse(result.final_positions)
            self.assertEqual(result.fills[-1].tax, Decimal("0.30"))
            self.assertEqual(result.fills[-1].fee, Decimal("0.15"))
