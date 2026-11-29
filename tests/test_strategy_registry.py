import unittest
from datetime import datetime, timezone

import pandas as pd

from backend.strategies.basic_strategies import BasicStrategy
from backend.strategies.buy_and_hold import BuyAndHold
from backend.strategies.strategy_contract import (
    SignalAction,
    StrategyContext,
)
from backend.strategies.strategy_registry import (
    list_strategies,
    create_strategy,
    allows_annotated_gaps,
)

class StrategyRegistryTests(unittest.TestCase):

    def test_registered_order_and_labels(self):
        definitions = list_strategies()

        self.assertEqual(
            [item.key for item in definitions[:3]],
            [
                "buy_and_hold",
                "buy_hold",
                "round_trip",
            ],
        )

        self.assertEqual(
            [item.key for item in definitions[3:]],
            ["ma", "kd", "macd", "rsi"],
        )

        self.assertEqual(
            [item.label for item in definitions[:3]],
            [
                "Buy and Hold（基準／除錯）",
                "首次訊號買進並持有（原 IOC 測試）",
                "首次買進、第二次訊號賣出",
            ],
        )

    def test_factory_types_and_independence(self):
        benchmark = create_strategy("buy_and_hold", 100)
        buy_hold = create_strategy("buy_hold", 100)
        round_trip = create_strategy("round_trip", 100)

        self.assertIsInstance(benchmark, BuyAndHold)
        self.assertIsInstance(buy_hold, BasicStrategy)
        self.assertIsInstance(round_trip, BasicStrategy)

        self.assertEqual(buy_hold.mode, "buy_hold")
        self.assertEqual(round_trip.mode, "round_trip")

        self.assertIsNot(
            create_strategy("buy_hold", 100),
            create_strategy("buy_hold", 100),
        )

        self.assertTrue(
            benchmark.liquidate_at_final_open
        )

        self.assertFalse(
            getattr(
                buy_hold,
                "liquidate_at_final_open",
                False,
            )
        )

    def test_reject_unknown_and_invalid_quantity(self):
        with self.assertRaises(ValueError):
            create_strategy("unknown_strategy", 100)

        for quantity in (0, -1, 1.5, True, "100"):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    create_strategy(
                        "buy_hold",
                        quantity,
                    )

    def test_missing_data_eligibility(self):
        self.assertTrue(
            allows_annotated_gaps("buy_and_hold")
        )

        self.assertFalse(
            allows_annotated_gaps("buy_hold")
        )

        self.assertFalse(
            allows_annotated_gaps("round_trip")
        )

        with self.assertRaises(ValueError):
            allows_annotated_gaps("unknown_strategy")

    def test_original_signal_sequence(self):
        as_of = datetime(
            2020, 1, 2, tzinfo=timezone.utc
        )

        for mode in ("buy_hold", "round_trip"):
            strategy = create_strategy(mode, 100)

            history_one = pd.DataFrame({
                "close": [10],
            })
            history_two = pd.DataFrame({
                "close": [10, 11],
            })
            history_three = pd.DataFrame({
                "close": [10, 11, 12],
            })

            contexts = [
                StrategyContext(
                    instrument_id="TWSE:2330",
                    as_of=as_of,
                    history=history,
                )
                for history in (
                    history_one,
                    history_two,
                    history_three,
                )
            ]

            signals = [
                strategy.on_bar(context)
                for context in contexts
            ]

            self.assertEqual(
                signals[0].action,
                SignalAction.BUY,
            )
            self.assertEqual(
                signals[0].quantity,
                100,
            )

            if mode == "round_trip":
                self.assertEqual(
                    signals[1].action,
                    SignalAction.SELL,
                )
            else:
                self.assertIsNone(signals[1])

            self.assertIsNone(signals[2])

if __name__ == "__main__":
    unittest.main()
