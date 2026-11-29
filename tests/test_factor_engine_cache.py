import unittest
import pandas as pd

from backend.factors.factor_interface import Factor
from backend.factors.factor_registry import FactorRegistry, FactorSpec
from backend.factors.factor_engine import FactorEngine
from backend.factors.factor_cache import FactorCache


class SampleFactor(Factor):

    name = "sample"
    version = "1.0.0"
    required_columns = ("close",)
    calls = 0

    def normalize_parameters(self, p):
        return {"period": p.get("period", 2)}

    def required_history(self, p):
        return p["period"]

    def calculate(self, data, p):
        SampleFactor.calls += 1
        return data["close"].rolling(p["period"]).mean()


class MockEnvironment:

    def __init__(self):
        self.data = pd.DataFrame({
            "instrument_id": ["TEST"] * 5,
            "interval": ["1d"] * 5,
            "close": [10., 20., 30., 40., 50.],
        })

    def get_history(self, instrument_id, count, interval):
        return self.data.tail(count).copy()


class TestFactorEngineCache(unittest.TestCase):

    def setUp(self):

        SampleFactor.calls = 0

        registry = FactorRegistry()

        registry.register(FactorSpec(
            "sample",
            "1.0.0",
            __name__,
            "SampleFactor",
        ))

        self.env = MockEnvironment()
        self.cache = FactorCache()

        self.engine = FactorEngine(
            registry,
            self.env,
            cache=self.cache,
        )

    def run_factor(self, **kwargs):

        kwargs.setdefault("use_cache", True)

        return self.engine.calculate(
            "sample",
            "TEST",
            **kwargs,
        )

    def test_cache_hit(self):

        self.assertFalse(self.run_factor()["cache_hit"])
        self.assertTrue(self.run_factor()["cache_hit"])
        self.assertEqual(SampleFactor.calls, 1)

    def test_accuracy(self):

        result = self.run_factor()["result"]
        self.assertEqual(result.iloc[-1], 45)

    def test_parameter_isolation(self):

        self.run_factor()

        result = self.run_factor(
            parameters={"period": 3}
        )

        self.assertFalse(result["cache_hit"])
        self.assertEqual(result["result"].iloc[-1], 40)

    def test_history_isolation(self):

        self.run_factor()

        result = self.run_factor(history_count=3)

        self.assertFalse(result["cache_hit"])
        self.assertEqual(len(result["result"]), 3)

    def test_data_change(self):

        self.run_factor()

        self.env.data.loc[4, "close"] = 100

        result = self.run_factor()

        self.assertFalse(result["cache_hit"])
        self.assertEqual(result["result"].iloc[-1], 70)

    def test_result_isolation(self):

        self.run_factor()
        result = self.run_factor()

        result["result"].iloc[-1] = 999

        self.assertEqual(
            self.run_factor()["result"].iloc[-1],
            45,
        )

    def test_cache_disabled(self):

        self.run_factor()

        result = self.run_factor(use_cache=False)

        self.assertFalse(result["cache_hit"])
        self.assertEqual(SampleFactor.calls, 2)

    def test_cache_clear(self):

        self.run_factor()
        self.engine.clear_cache()

        self.assertEqual(
            self.cache.get_statistics()["entries"], 0
        )

        self.assertFalse(self.run_factor()["cache_hit"])

    def test_statistics(self):

        self.run_factor()
        self.run_factor()

        stats = self.engine.get_cache_statistics()

        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)


if __name__ == "__main__":
    unittest.main()