import unittest
from decimal import Decimal

from backend.strategies.basic_strategies import BasicStrategy
from backend.strategies.buy_and_hold import BuyAndHold
from backend.strategies.strategy_registry import (
    StrategyParameter,
    list_strategies,
    validate_parameter,
    validate_strategy_parameters,
    create_strategy,
    create_strategy_with_parameters,
)

class StrategyParameterTests(unittest.TestCase):

    def test_builtin_parameter_definitions(self):
        definitions = list_strategies()

        self.assertEqual(len(definitions), 7)

        for definition in definitions[:3]:
            self.assertEqual(
                len(definition.parameters),
                1,
            )

            parameter = definition.parameters[0]

            self.assertEqual(
                parameter.key,
                "quantity",
            )
            self.assertEqual(
                parameter.kind,
                "integer",
            )
            self.assertEqual(
                parameter.default,
                "100",
            )

    def test_defaults_and_explicit_parameters(self):
        for key in (
            "buy_and_hold",
            "buy_hold",
            "round_trip",
        ):
            self.assertEqual(
                validate_strategy_parameters(
                    key,
                    {},
                ),
                {"quantity": 100},
            )

            self.assertEqual(
                validate_strategy_parameters(
                    key,
                    {"quantity": "250"},
                ),
                {"quantity": 250},
            )

    def test_integer_validation(self):
        for invalid in (
            "",
            "0",
            "-1",
            "1.5",
            "abc",
            "  ",
            True,
            1.5,
        ):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    validate_strategy_parameters(
                        "buy_and_hold",
                        {"quantity": invalid},
                    )

    def test_unknown_parameter_rejected(self):
        with self.assertRaises(ValueError):
            validate_strategy_parameters(
                "buy_and_hold",
                {
                    "quantity": "100",
                    "unexpected": "123",
                },
            )

        with self.assertRaises(ValueError):
            validate_strategy_parameters(
                "unknown_strategy",
                {"quantity": "100"},
            )

    def test_decimal_contract(self):
        parameter = StrategyParameter(
            key="ratio",
            label="測試比率",
            kind="decimal",
            default="0.5",
            minimum="0",
            maximum="1",
        )

        self.assertEqual(
            validate_parameter(
                parameter,
                "0.25",
            ),
            Decimal("0.25"),
        )

        for invalid in (
            "-0.1",
            "1.1",
            "NaN",
            "Infinity",
            "abc",
            True,
        ):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    validate_parameter(
                        parameter,
                        invalid,
                    )

    def test_factory_with_parameters(self):
        benchmark = create_strategy_with_parameters(
            "buy_and_hold",
            {"quantity": "250"},
        )

        self.assertIsInstance(
            benchmark,
            BuyAndHold,
        )

        self.assertEqual(
            benchmark.quantity,
            Decimal("250"),
        )

        buy_hold = create_strategy_with_parameters(
            "buy_hold",
            {"quantity": "250"},
        )

        self.assertIsInstance(
            buy_hold,
            BasicStrategy,
        )

        self.assertEqual(
            buy_hold.quantity,
            250,
        )

        self.assertEqual(
            buy_hold.mode,
            "buy_hold",
        )

    def test_legacy_factory_preserved(self):
        old_factory = create_strategy(
            "buy_and_hold",
            100,
        )

        new_factory = create_strategy_with_parameters(
            "buy_and_hold",
            {"quantity": 100},
        )

        self.assertEqual(
            old_factory.quantity,
            new_factory.quantity,
        )

        self.assertEqual(
            old_factory.liquidate_at_final_open,
            new_factory.liquidate_at_final_open,
        )

if __name__ == "__main__":
    unittest.main()
