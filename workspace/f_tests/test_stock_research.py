
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np

from backend.research.stock_features import calculate_features
from backend.research.stock_classification import classify_stocks
from backend.research.stock_research import normalize_symbols


class ResearchTests(unittest.TestCase):

    def test_volatility(self):
        p = np.array([100., 105., 103., 110.])
        expected = np.std(p[1:] / p[:-1] - 1, ddof=1)
        result = calculate_features(p)
        self.assertAlmostEqual(
            result["volatility"], expected, places=12
        )

    def test_er_trend(self):
        self.assertAlmostEqual(
            calculate_features([100, 105, 110])["er"], 1.0
        )

    def test_er_reversal(self):
        self.assertAlmostEqual(
            calculate_features([100, 110, 100])["er"], 0.0
        )

    def test_er_flat(self):
        result = calculate_features([100, 100, 100])
        self.assertEqual(result["er"], 0.0)
        self.assertEqual(result["volatility"], 0.0)

    def test_invalid_prices(self):
        for p in ([100, 0, 101], [100, np.nan, 101], [100, 101]):
            with self.assertRaises(ValueError):
                calculate_features(p)

    def test_groups(self):
        records = [
            {"symbol": "A", "volatility": .1, "er": .9},
            {"symbol": "B", "volatility": .1, "er": .1},
            {"symbol": "C", "volatility": .01, "er": .9},
            {"symbol": "D", "volatility": .01, "er": .1},
        ]

        for row in records:
            row["status"] = "completed"

        report = classify_stocks(records)

        self.assertEqual(
            len(set(row["group"] for row in report["records"])),
            4,
        )

    def test_failed_excluded(self):
        records = [
            {"status": "completed", "volatility": .1, "er": .1},
            {"status": "completed", "volatility": .3, "er": .3},
            {"status": "failed"},
        ]

        result = classify_stocks(records)
        self.assertAlmostEqual(result["volatility_cutoff"], .2)
        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["records"][2]["group"], "未分類")

    def test_symbols(self):
        self.assertEqual(
            normalize_symbols("2330, 2317.TW, 2330"),
            ["2330.TW", "2317.TW"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
