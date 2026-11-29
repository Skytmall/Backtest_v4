import unittest
import numpy as np
import pandas as pd

from backend.factors.factor_registry import FactorRegistry
from backend.factors.factor_engine import FactorEngine
from backend.factors.factor_cache import FactorCache


class MockEnvironment:

    def __init__(self):
        self.data = pd.DataFrame({
            "instrument_id": ["TEST"] * 100,
            "interval": ["1d"] * 100,
            "close": np.arange(1., 101.),
        })

        self.visible_count = 100

    def get_history(self, instrument_id, count, interval):
        return self.data.iloc[:self.visible_count].tail(count).copy()


class TestBuiltinFactors(unittest.TestCase):

    def setUp(self):

        self.registry = FactorRegistry()
        self.registry.discover()

        self.env = MockEnvironment()

        self.engine = FactorEngine(
            self.registry,
            self.env,
            cache=FactorCache(),
        )

    def calculate(self, name, period=20, **kwargs):

        return self.engine.calculate(
            name=name,
            instrument_id="TEST",
            version="1.0.0",
            parameters={"period": period},
            **kwargs,
        )

    def test_discovery(self):

        for name in ("sma", "ema", "regression_slope"):
            self.assertTrue(
                self.registry.is_registered(name, "1.0.0")
            )

        self.assertEqual(
            self.registry.get_statistics()["loaded"], 0
        )

    def test_sma(self):

        result = self.calculate("sma")["result"]
        expected = self.env.data["close"].rolling(20).mean()

        np.testing.assert_allclose(
            result, expected, equal_nan=True
        )

    def test_ema(self):

        result = self.calculate("ema")["result"]

        expected = np.full(100, np.nan)
        expected[19] = 10.5

        alpha = 2 / 21

        for i in range(20, 100):
            expected[i] = (
                alpha * (i + 1)
                + (1 - alpha) * expected[i - 1]
            )

        np.testing.assert_allclose(
            result, expected, equal_nan=True
        )

    def test_regression_slope(self):

        result = self.calculate("regression_slope")["result"]

        self.assertTrue(result.iloc[:19].isna().all())

        np.testing.assert_allclose(
            result.iloc[19:], 1.0
        )

    def test_insufficient_history(self):

        self.env.visible_count = 10

        result = self.calculate("sma")

        self.assertEqual(
            result["status"], "insufficient_history"
        )

    def test_recursive_history(self):

        with self.assertRaises(ValueError):
            self.calculate("ema", history_count=30)

    def test_cache(self):

        for name in ("sma", "ema", "regression_slope"):

            with self.subTest(factor=name):

                first = self.calculate(name, use_cache=True)
                second = self.calculate(name, use_cache=True)

                self.assertFalse(first["cache_hit"])
                self.assertTrue(second["cache_hit"])

                pd.testing.assert_series_equal(
                    first["result"], second["result"]
                )

    def test_prefix_invariance(self):

        for name in ("sma", "ema", "regression_slope"):

            with self.subTest(factor=name):

                self.env.visible_count = 50
                first = self.calculate(name)["result"]

                self.env.visible_count = 100
                second = self.calculate(name)["result"]

                np.testing.assert_allclose(
                    first,
                    second.iloc[:50],
                    equal_nan=True,
                )

    def test_invalid_parameters(self):

        for name in ("sma", "ema", "regression_slope"):

            with self.subTest(factor=name):
                with self.assertRaises(ValueError):
                    self.calculate(name, period=0)


if __name__ == "__main__":
    unittest.main()