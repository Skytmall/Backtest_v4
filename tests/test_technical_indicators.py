import unittest

import numpy as np
import pandas as pd

from backend.factors.technical_indicators import (
    ma,
    kd,
    macd,
    rsi,
)

class TechnicalIndicatorTests(unittest.TestCase):

    def setUp(self):
        close = pd.Series(
            [float(value) for value in range(1, 101)]
        )

        self.frame = pd.DataFrame({
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
        })

    def test_sma(self):
        result = ma(
            self.frame,
            period=3,
            method="sma",
        )

        self.assertTrue(
            np.isnan(result.iloc[0])
        )

        self.assertTrue(
            np.isnan(result.iloc[1])
        )

        self.assertAlmostEqual(
            result.iloc[2],
            2.0,
        )

        self.assertAlmostEqual(
            result.iloc[3],
            3.0,
        )

    def test_ema(self):
        result = ma(
            self.frame,
            period=3,
            method="ema",
        )

        self.assertTrue(
            np.isnan(result.iloc[0])
        )

        self.assertTrue(
            np.isnan(result.iloc[1])
        )

        self.assertTrue(
            np.isfinite(result.iloc[2])
        )

    def test_kd(self):
        result = kd(self.frame)

        self.assertEqual(
            list(result.columns),
            ["RSV", "K", "D"],
        )

        self.assertTrue(
            result.iloc[:8].isna().all().all()
        )

        self.assertTrue(
            result.iloc[8:].notna().all().all()
        )

        self.assertTrue(
            result.iloc[8:].ge(0).all().all()
        )

        self.assertTrue(
            result.iloc[8:].le(100).all().all()
        )

    def test_kd_flat_market(self):
        frame = pd.DataFrame({
            "high": [10.0] * 20,
            "low": [10.0] * 20,
            "close": [10.0] * 20,
        })

        result = kd(frame)

        self.assertAlmostEqual(
            result["RSV"].iloc[-1],
            50.0,
        )

        self.assertAlmostEqual(
            result["K"].iloc[-1],
            50.0,
        )

        self.assertAlmostEqual(
            result["D"].iloc[-1],
            50.0,
        )

    def test_macd(self):
        result = macd(self.frame)

        self.assertEqual(
            list(result.columns),
            ["DIF", "DEA", "HIST"],
        )

        self.assertTrue(
            np.isnan(result["DIF"].iloc[24])
        )

        self.assertTrue(
            np.isfinite(result["DIF"].iloc[25])
        )

        self.assertTrue(
            np.isnan(result["DEA"].iloc[32])
        )

        self.assertTrue(
            np.isfinite(result["DEA"].iloc[33])
        )

        self.assertAlmostEqual(
            result["HIST"].iloc[-1],
            result["DIF"].iloc[-1]
            - result["DEA"].iloc[-1],
        )

    def test_rsi_rising(self):
        result = rsi(self.frame, period=14)

        self.assertTrue(
            result.iloc[:14].isna().all()
        )

        self.assertAlmostEqual(
            result.iloc[14],
            100.0,
        )

        self.assertAlmostEqual(
            result.iloc[-1],
            100.0,
        )

    def test_rsi_flat(self):
        frame = pd.DataFrame({
            "close": [10.0] * 30,
        })

        result = rsi(frame, period=14)

        self.assertAlmostEqual(
            result.iloc[-1],
            50.0,
        )

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            ma(self.frame, period=0)

        with self.assertRaises(ValueError):
            ma(
                self.frame,
                method="unknown",
            )

        with self.assertRaises(ValueError):
            kd(self.frame, k_smooth=0)

        with self.assertRaises(ValueError):
            macd(
                self.frame,
                fast=26,
                slow=12,
            )

        with self.assertRaises(ValueError):
            rsi(self.frame, period=-1)

    def test_prefix_invariance(self):
        full = self.frame

        prefix = self.frame.iloc[:60].copy()

        calculations = (
            lambda data: ma(data, 20),
            lambda data: kd(data),
            lambda data: macd(data),
            lambda data: rsi(data),
        )

        for calculate in calculations:
            with self.subTest(
                indicator=calculate(full).__class__.__name__
            ):
                first = calculate(prefix)
                second = calculate(full).iloc[:60]

                if isinstance(first, pd.DataFrame):
                    pd.testing.assert_frame_equal(
                        first,
                        second,
                    )
                else:
                    pd.testing.assert_series_equal(
                        first,
                        second,
                    )

if __name__ == "__main__":
    unittest.main()
