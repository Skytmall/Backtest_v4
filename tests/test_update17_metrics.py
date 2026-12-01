import unittest
from backend.backtest.performance_analysis import annual_trade_metrics

class AnnualTradesTests(unittest.TestCase):
    def test_observed_zero_year_and_partial_year(self):
        self.assertEqual(annual_trade_metrics({2020: 5, 2022: 2}, {2020, 2021, 2022}),
                         {"annual_trade_count_mean": 7/3, "annual_trade_count_median": 2.0})
    def test_empty(self):
        self.assertEqual(annual_trade_metrics({}, set()),
                         {"annual_trade_count_mean": None, "annual_trade_count_median": None})

if __name__ == "__main__":
    unittest.main()
