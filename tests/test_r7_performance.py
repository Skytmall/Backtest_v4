import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd

from backend.backtest.performance_analysis import analyze_advanced, analyze_equity
from backend.strategies.strategy_contract import SignalAction


def fill(day, action, quantity, price, fee="0", tax="0"):
    return SimpleNamespace(instrument_id="TWSE:2330", action=action,
        quantity=Decimal(quantity), price=Decimal(price), fee=Decimal(fee),
        tax=Decimal(tax), filled_at=datetime(2020, 1, day, tzinfo=timezone.utc))


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.equity = pd.DataFrame({"as_of": pd.to_datetime([
            "2020-01-01T00:00Z", "2020-01-02T00:00Z", "2020-01-03T00:00Z"]),
            "equity": [100, 110, 99]})

    def test_fifo_partial_multiple_lots_and_costs(self):
        fills = [fill(1, SignalAction.BUY, "2", "10", "2"),
                 fill(2, SignalAction.BUY, "2", "20", "2"),
                 fill(3, SignalAction.SELL, "3", "30", "3", "1")]
        result = analyze_advanced(self.equity, fills)
        self.assertEqual(result["closed_trades"][0]["cost"], Decimal("43"))
        self.assertEqual(result["closed_trades"][0]["profit"], Decimal("43"))
        self.assertEqual(result["open_positions"]["TWSE:2330"], Decimal("1"))
        self.assertEqual(result["win_rate"], 100)
        self.assertIsNone(result["profit_factor"])

    def test_loss_profit_factor_and_no_fills(self):
        fills = [fill(1, SignalAction.BUY, "2", "10"),
                 fill(2, SignalAction.SELL, "1", "20"),
                 fill(3, SignalAction.SELL, "1", "5")]
        result = analyze_advanced(self.equity, fills)
        self.assertEqual(result["profit_factor"], 2)
        self.assertEqual(result["completed_trades"], 2)
        self.assertEqual(result["win_rate"], 50)
        self.assertEqual(result["average_trade_return_pct"], 25)
        self.assertIsNone(analyze_advanced(self.equity, [])["win_rate"])

    def test_insufficient_and_invalid(self):
        one = self.equity.iloc[:1]
        result = analyze_advanced(one, [])
        self.assertIsNone(result["cagr"])
        self.assertIsNone(result["sharpe"])
        with self.assertRaises(ValueError):
            analyze_advanced(self.equity, [fill(1, SignalAction.SELL, "1", "10")])
        self.assertEqual(analyze_equity(self.equity, 100)["final_equity"], 99)

    def test_cagr_and_daily_sharpe(self):
        result = analyze_advanced(self.equity, [])
        self.assertAlmostEqual(result["cagr"], (0.99 ** (365.25 / 2)) - 1)
        self.assertAlmostEqual(result["sharpe"], 0.0, places=10)


if __name__ == "__main__":
    unittest.main()
