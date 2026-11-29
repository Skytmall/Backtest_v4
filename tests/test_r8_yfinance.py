import unittest
from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from backend.market.yfinance_backtest import download_twse_snapshot, YFinanceDataError


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.raw = pd.DataFrame({
            ("Open", "2330.TW"): [10, 11], ("High", "2330.TW"): [12, 12],
            ("Low", "2330.TW"): [9, 10], ("Close", "2330.TW"): [11, 11],
            ("Volume", "2330.TW"): [100, 200]},
            index=pd.to_datetime(["2020-01-02", "2020-01-03"]))
        self.calendar = {"days": {"2020-01-02": {"status": "trading"},
                                  "2020-01-03": {"status": "trading"}}}

    @patch("backend.market.yfinance_backtest.prepare_daily_backtest_bars", side_effect=lambda data, *a, **k: data)
    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_download_snapshot(self, download, calendar, adapter):
        download.return_value = self.raw
        calendar.return_value = self.calendar
        frame, audit = download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 3))
        self.assertEqual(download.call_args.kwargs["end"], "2020-01-04")
        self.assertIs(download.call_args.kwargs["auto_adjust"], False)
        self.assertEqual(list(frame["close"]), [11, 11])
        self.assertEqual(audit["source_mode"], "yfinance")
        self.assertEqual(adapter.call_args.kwargs["availability_mode"], "estimated")

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_missing_session_rejected(self, download, calendar):
        download.return_value = self.raw.iloc[:1]
        calendar.return_value = self.calendar
        with self.assertRaisesRegex(ValueError, "缺少"):
            download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 3))

    def test_invalid_symbol(self):
        with self.assertRaises(ValueError):
            download_twse_snapshot("AAPL", date(2020, 1, 2), date(2020, 1, 3))

    @patch("yfinance.download")
    def test_real_calendar_and_adapter(self, download):
        download.return_value = self.raw
        frame, audit = download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 3))
        self.assertEqual(len(frame), 2)
        self.assertTrue(frame["availability_basis"].eq("estimated").all())
        self.assertEqual(audit["calendar"]["exchange_code"], "XTAI")

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    @patch("backend.market.yfinance_backtest.prepare_daily_backtest_bars", side_effect=lambda data, *a, **k: data)
    def test_today_and_future_are_truncated_once(self, adapter, download, calendar):
        download.return_value = self.raw
        calendar.return_value = self.calendar
        for hour in (0, 15, 23):
            calls = []
            def clock():
                calls.append(1)
                return datetime(2020, 1, 4, hour, tzinfo=ZoneInfo("Asia/Taipei")).date()
            _, audit = download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 8), today=clock)
            self.assertEqual(len(calls), 1)
            self.assertEqual(audit["end_inclusive"], "2020-01-08")
            self.assertEqual(audit["effective_end_inclusive"], "2020-01-03")
            self.assertEqual(audit["last_bar_date"], "2020-01-03")
            self.assertTrue(audit["truncation_reason"])
            self.assertEqual(download.call_args.kwargs["end"], "2020-01-04")
            self.assertEqual(calendar.call_args.args[-1], "2020-01-04")

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_midnight_and_empty_effective_interval(self, download, calendar):
        with self.assertRaisesRegex(YFinanceDataError, "沒有可驗證"):
            download_twse_snapshot("2330.TW", date(2020, 1, 4), date(2020, 1, 5), today=lambda: date(2020, 1, 4))
        calendar.assert_not_called()
        download.assert_not_called()
        calendar.return_value = {"days": {"2020-01-04": {"status": "closed"}}}
        with self.assertRaisesRegex(YFinanceDataError, "無交易日"):
            download_twse_snapshot("2330.TW", date(2020, 1, 4), date(2020, 1, 4), today=lambda: date(2020, 1, 5))
        download.assert_not_called()

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    @patch("backend.market.yfinance_backtest.prepare_daily_backtest_bars", side_effect=lambda data, *a, **k: data)
    def test_taipei_midnight_boundary(self, adapter, download, calendar):
        download.return_value = self.raw
        calendar.return_value = self.calendar
        for moment, effective in (("2020-01-03 23:59:59", "2020-01-02"),
                                  ("2020-01-04 00:00:00", "2020-01-03")):
            local_now = pd.Timestamp(moment, tz="Asia/Taipei")
            calendar.return_value = {"days": {day: record for day, record in self.calendar["days"].items() if day <= effective}}
            download.return_value = self.raw.iloc[:1] if effective.endswith("02") else self.raw
            _, audit = download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 4), today=lambda: local_now.date())
            self.assertEqual(audit["effective_end_inclusive"], effective)

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_yahoo_empty_distinct_from_no_sessions(self, download, calendar):
        calendar.return_value = self.calendar
        download.return_value = pd.DataFrame()
        with self.assertRaisesRegex(YFinanceDataError, "下載結果為空"):
            download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 3))

    @patch(
        "backend.market.yfinance_backtest.prepare_daily_backtest_bars",
        side_effect=lambda data, *a, **k: data,
    )
    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_calendar_preserved_and_missing_annotated(
        self, download, calendar, adapter
    ):
        original = {
            "days": {
                "2020-01-02": {
                    "status": "trading",
                    "sessions": ["original"],
                },
                "2020-01-03": {
                    "status": "trading",
                    "sessions": ["original"],
                },
            },
            "provenance": {"library_version": "fixture"},
        }

        calendar.return_value = original
        download.return_value = self.raw.iloc[:1].copy()

        frame, audit = download_twse_snapshot(
            "2330.TW",
            date(2020, 1, 2),
            date(2020, 1, 3),
            missing_data_policy="skip_annotated",
        )

        used_calendar = adapter.call_args.args[1]

        self.assertEqual(used_calendar, original)
        self.assertEqual(
            original["days"]["2020-01-03"]["status"],
            "trading",
        )
        self.assertEqual(
            audit["missing_dates"],
            ["2020-01-03"],
        )
        self.assertEqual(audit["missing_count"], 1)
        self.assertEqual(audit["expected_sessions"], 2)
        self.assertEqual(audit["observed_sessions"], 1)
        self.assertEqual(audit["coverage_ratio"], 0.5)
        self.assertFalse(audit["data_complete"])
        self.assertEqual(audit["calendar_corrections"], [])
        self.assertEqual(
            audit["calendar"]["library_version"],
            "fixture",
        )
        self.assertEqual(len(frame), 1)

    @patch(
        "backend.market.yfinance_backtest.prepare_daily_backtest_bars",
        side_effect=lambda data, *a, **k: data,
    )
    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_calendar_closed_date_is_rejected(
        self, download, calendar, adapter
    ):
        calendar.return_value = {
            "days": {
                "2020-01-02": {"status": "trading"},
                "2020-01-03": {"status": "closed"},
                "2020-01-04": {"status": "trading"},
            }
        }

        raw = self.raw.copy()
        raw.index = pd.to_datetime([
            "2020-01-02",
            "2020-01-04",
        ])

        download.return_value = raw

        frame, audit = download_twse_snapshot(
            "2330.TW",
            date(2020, 1, 2),
            date(2020, 1, 4),
        )

        self.assertEqual(len(frame), 2)
        self.assertEqual(audit["missing_dates"], [])
        self.assertEqual(audit["calendar_corrections"], [])

        extra = raw.iloc[[0]].copy()
        extra.index = pd.to_datetime(["2020-01-03"])

        download.return_value = pd.concat([
            raw.iloc[:1],
            extra,
            raw.iloc[1:],
        ])

        with self.assertRaisesRegex(YFinanceDataError, "出現非預期日期.*2020-01-03"):
            download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 4),
                                   missing_data_policy="strict")
        frame, audit = download_twse_snapshot("2330.TW", date(2020, 1, 2), date(2020, 1, 4),
                                             missing_data_policy="skip_annotated")
        self.assertEqual(len(frame), 2)
        self.assertEqual(audit["calendar_conflict_dates"], ["2020-01-03"])
        self.assertEqual(audit["missing_dates"], [])

    @patch("backend.market.yfinance_backtest.fetch_market_calendar")
    @patch("yfinance.download")
    def test_normal_sessions_remain_required(
        self, download, calendar
    ):
        for day in (
            "2019-09-09",
            "2021-04-06",
            "2025-08-01",
        ):
            next_day = (
                pd.Timestamp(day) + pd.Timedelta(days=1)
            ).strftime("%Y-%m-%d")

            calendar.return_value = {
                "days": {
                    day: {"status": "trading"},
                    next_day: {"status": "trading"},
                }
            }

            download.return_value = (
                self.raw.iloc[:1].copy()
            )

            download.return_value.index = (
                pd.to_datetime([next_day])
            )

            with self.assertRaisesRegex(
                YFinanceDataError,
                "缺少交易日日線.*" + day,
            ):
                download_twse_snapshot(
                    "2330.TW",
                    date.fromisoformat(day),
                    date.fromisoformat(next_day),
                    missing_data_policy="strict",
                )



# ==================================================
# R06 - Missing OHLCV regression tests
# ==================================================

class MissingOHLCVTests(unittest.TestCase):

    def setUp(self):

        self.columns = [
            "Open",
            "High",
            "Low",
            "Close",
            "Volume",
        ]

        self.raw = pd.DataFrame(
            [
                [10.0, 12.0, 9.0, 11.0, 100.0],
                [11.0, 13.0, 10.0, 12.0, 200.0],
                [12.0, 14.0, 11.0, 13.0, 300.0],
            ],
            columns=pd.MultiIndex.from_tuples([
                (column, "2330.TW")
                for column in self.columns
            ]),
            index=pd.to_datetime([
                "2020-01-06",
                "2020-01-07",
                "2020-01-08",
            ]),
        )

        self.calendar = {
            "days": {
                day: {"status": "trading"}
                for day in (
                    "2020-01-06",
                    "2020-01-07",
                    "2020-01-08",
                )
            },
            "provenance": {
                "source": "R06 fixture"
            },
        }

        self.start = date(2020, 1, 6)
        self.end = date(2020, 1, 8)

        self.nan = float("nan")


    def blank(self, row, volume=None):

        self.raw.iloc[row, :4] = self.nan

        self.raw.iloc[row, 4] = (
            self.nan
            if volume is None
            else volume
        )


    def fetch(
        self,
        policy="strict",
        end=None,
        today=None,
        confirm_missing=None,
    ):

        with patch(
            "yfinance.download",
            return_value=self.raw,
        ) as download, patch(
            "backend.market.yfinance_backtest.fetch_market_calendar",
            return_value=self.calendar,
        ), patch(
            "backend.market.yfinance_backtest.prepare_daily_backtest_bars",
            side_effect=lambda data, *a, **k: data,
        ) as adapter:

            try:

                return download_twse_snapshot(
                    "2330.TW",
                    self.start,
                    self.end if end is None else end,
                    today=(
                        today
                        if today is not None
                        else lambda: date(2020, 1, 9)
                    ),
                    missing_data_policy=policy,
                    confirm_missing=confirm_missing,
                )

            finally:

                self.adapter_calls = adapter.call_count

                self.download_calls = download.call_count

                self.download_arguments = (
                    download.call_args
                )


    def assert_rejected(
        self,
        policy,
        pattern=None,
    ):

        if pattern is None:

            with self.assertRaises(
                YFinanceDataError
            ):

                self.fetch(policy)

        else:

            with self.assertRaisesRegex(
                YFinanceDataError,
                pattern,
            ):

                self.fetch(policy)

        self.assertEqual(
            self.adapter_calls,
            0,
        )


    def test_r06_01_normal_data(self):

        frame, audit = self.fetch()

        self.assertEqual(
            list(frame["close"]),
            [11.0, 12.0, 13.0],
        )

        self.assertEqual(audit["missing_dates"], [])
        self.assertEqual(audit["blank_row_dates"], [])
        self.assertEqual(audit["absent_row_dates"], [])
        self.assertEqual(audit["blank_row_count"], 0)
        self.assertEqual(audit["absent_row_count"], 0)

        self.assertTrue(audit["data_complete"])

        self.assertEqual(
            audit["coverage_ratio"],
            1.0,
        )


    def test_r06_02_blank_last_strict(self):

        self.blank(-1)

        self.assert_rejected(
            "strict",
            r"\u7f3a\u5c11\u4ea4\u6613\u65e5"
            r".*2020-01-08.*2020-01-07",
        )


    def test_r06_03_blank_last_skip(self):

        self.blank(-1)

        frame, audit = self.fetch(
            "skip_annotated"
        )

        self.assertEqual(
            list(frame["close"]),
            [11.0, 12.0],
        )

        self.assertEqual(
            audit["missing_dates"],
            ["2020-01-08"],
        )

        self.assertEqual(
            audit["blank_row_dates"],
            ["2020-01-08"],
        )

        self.assertEqual(
            audit["absent_row_dates"],
            [],
        )

        self.assertEqual(
            audit["blank_row_count"],
            1,
        )

        self.assertEqual(
            audit["last_bar_date"],
            "2020-01-07",
        )

        self.assertEqual(
            audit["effective_end_inclusive"],
            "2020-01-08",
        )

        self.assertEqual(
            audit["expected_sessions"],
            3,
        )

        self.assertEqual(
            audit["observed_sessions"],
            2,
        )

        self.assertAlmostEqual(
            audit["coverage_ratio"],
            2 / 3,
        )

        self.assertFalse(
            audit["data_complete"]
        )

        self.assertEqual(
            audit["execution_safety"],
            "pending_validation",
        )


    def test_r06_04_blank_zero_volume(self):

        self.blank(-1, volume=0.0)

        frame, audit = self.fetch(
            "skip_annotated"
        )

        self.assertEqual(len(frame), 2)

        self.assertEqual(
            audit["blank_row_dates"],
            ["2020-01-08"],
        )


    def test_r06_05_internal_blank(self):

        self.blank(1)

        self.assert_rejected(
            "strict",
            "2020-01-07",
        )

        frame, audit = self.fetch(
            "skip_annotated"
        )

        self.assertEqual(
            list(frame["close"]),
            [11.0, 13.0],
        )

        self.assertEqual(
            audit["missing_dates"],
            ["2020-01-07"],
        )

        self.assertEqual(
            frame["timestamp"]
            .dt.tz_convert("Asia/Taipei")
            .dt.strftime("%Y-%m-%d")
            .tolist(),
            ["2020-01-06", "2020-01-08"],
        )

        self.assertEqual(
            audit["last_bar_date"],
            "2020-01-08",
        )


    def test_r06_06_blank_and_absent(self):

        self.blank(1)

        self.raw = self.raw.iloc[:2].copy()

        frame, audit = self.fetch(
            "skip_annotated"
        )

        self.assertEqual(len(frame), 1)

        self.assertEqual(
            audit["blank_row_dates"],
            ["2020-01-07"],
        )

        self.assertEqual(
            audit["absent_row_dates"],
            ["2020-01-08"],
        )

        self.assertEqual(
            audit["missing_dates"],
            ["2020-01-07", "2020-01-08"],
        )

        self.assertEqual(
            audit["missing_count"],
            2,
        )

        self.assertEqual(
            audit["blank_row_count"],
            1,
        )

        self.assertEqual(
            audit["absent_row_count"],
            1,
        )

        self.assertAlmostEqual(
            audit["coverage_ratio"],
            1 / 3,
        )


    def test_r06_07_partial_missing(self):

        original = self.raw.copy(deep=True)

        for policy in (
            "strict",
            "skip_annotated",
        ):

            for index, column in enumerate(
                self.columns
            ):

                with self.subTest(
                    policy=policy,
                    column=column,
                ):

                    self.raw = original.copy(
                        deep=True
                    )

                    self.raw.iloc[-1, index] = (
                        self.nan
                    )

                    if policy == "strict":
                        self.assert_rejected(policy, "2020-01-08.*" + column.lower())
                    else:
                        frame, audit = self.fetch(policy)
                        self.assertEqual(len(frame), 2)
                        self.assertEqual(audit["missing_dates"], ["2020-01-08"])
                        self.assertEqual(audit["row_issues"][0]["code"], "partial_missing")


    def test_r06_08_invalid_numeric(self):

        original = self.raw.copy(deep=True)

        cases = [
            (3, float("inf")),
            (3, float("-inf")),
            (3, -1.0),
            (3, 0.0),
            (4, -1.0),
            (4, float("inf")),
            (3, "invalid"),
        ]

        for policy in (
            "strict",
            "skip_annotated",
        ):

            for index, value in cases:

                with self.subTest(
                    policy=policy,
                    index=index,
                    value=value,
                ):

                    self.raw = original.copy(
                        deep=True
                    )

                    if isinstance(value, str):

                        column = self.raw.columns[index]

                        self.raw[column] = (
                            self.raw[column]
                            .astype(object)
                        )

                    self.raw.iloc[-1, index] = value

                    if policy == "strict":
                        self.assert_rejected(policy)
                    else:
                        frame, audit = self.fetch(policy)
                        self.assertEqual(len(frame), 2)
                        self.assertEqual(audit["invalid_row_dates"], ["2020-01-08"])


    def test_r06_09_invalid_ohlc(self):

        original = self.raw.copy(deep=True)

        for index, value in (
            (1, 10.0),
            (2, 15.0),
        ):

            for policy in (
                "strict",
                "skip_annotated",
            ):

                with self.subTest(
                    index=index,
                    policy=policy,
                ):

                    self.raw = original.copy(
                        deep=True
                    )

                    self.raw.iloc[-1, index] = value

                    if policy == "strict":
                        self.assert_rejected(policy, "2020-01-08")
                    else:
                        frame, audit = self.fetch(policy)
                        self.assertEqual(len(frame), 2)
                        self.assertEqual(audit["invalid_row_dates"], ["2020-01-08"])


    def test_r06_10_blank_with_volume(self):

        for volume in (
            100.0,
            -1.0,
            float("inf"),
        ):

            self.blank(
                -1,
                volume=volume,
            )

            for policy in (
                "strict",
                "skip_annotated",
            ):

                with self.subTest(
                    volume=volume,
                    policy=policy,
                ):

                    if policy == "strict":
                        self.assert_rejected(policy, "2020-01-08")
                    else:
                        frame, audit = self.fetch(policy)
                        self.assertEqual(len(frame), 2)
                        self.assertEqual(audit["invalid_row_dates"], ["2020-01-08"])


    def test_r06_11_all_blank(self):

        for row in range(
            len(self.raw)
        ):

            self.blank(row)

        for policy in (
            "strict",
            "skip_annotated",
        ):

            self.assert_rejected(
                policy,
                r"\u6c92\u6709\u6709\u6548"
                r"\u884c\u60c5",
            )


    def test_r06_12_closed_blank(self):

        self.blank(1)

        self.calendar["days"]["2020-01-07"]["status"] = "closed"

        for policy in ("strict", "skip_annotated"):
            with self.subTest(policy=policy):

                frame, audit = self.fetch(policy)

                self.assertEqual(len(frame), 2)
                self.assertEqual(audit["missing_dates"], [])
                self.assertEqual(audit["blank_row_dates"], [])
                self.assertEqual(
                    audit["closed_blank_dates"],
                    ["2020-01-07"],
                )
                self.assertEqual(audit["closed_blank_count"], 1)
                self.assertEqual(audit["expected_sessions"], 2)
                self.assertEqual(audit["observed_sessions"], 2)
                self.assertEqual(audit["coverage_ratio"], 1.0)
                self.assertTrue(audit["data_complete"])

    def test_r06_12b_closed_adjusted_price_conflict(self):

        self.blank(1)

        self.calendar["days"]["2020-01-07"]["status"] = "closed"

        self.raw[("Adj Close", "2330.TW")] = [
            11.0, 12.0, 13.0
        ]

        for policy in ("strict", "skip_annotated"):
            with self.subTest(policy=policy):
                if policy == "strict":
                    self.assert_rejected(policy, "2020-01-07")
                else:
                    frame, audit = self.fetch(policy)
                    self.assertEqual(len(frame), 2)
                    self.assertEqual(audit["calendar_conflict_dates"], ["2020-01-07"])

    def test_r06_12c_closed_zero_volume_placeholder(self):

        self.blank(1, volume=0.0)
        self.calendar["days"]["2020-01-07"]["status"] = "closed"

        for policy in ("strict", "skip_annotated"):
            with self.subTest(policy=policy):
                frame, audit = self.fetch(policy)
                self.assertEqual(len(frame), 2)
                self.assertEqual(audit["closed_blank_count"], 1)
                self.assertEqual(audit["missing_count"], 0)


    def test_mp10_closed_priced_all_policies(self):
        self.calendar["days"]["2020-01-07"]["status"] = "closed"
        self.raw.iloc[1, :4] = 11.0
        self.raw.iloc[1, 4] = 0.0
        self.raw[("Adj Close", "2330.TW")] = [10., 10., 12.]
        original = self.raw.copy(deep=True)
        self.assert_rejected("strict", "2020-01-07")
        for policy in ("skip_annotated", "retry_then_skip_annotated", "ask_each_time"):
            with self.subTest(policy=policy):
                requests = []
                frame, audit = self.fetch(policy, confirm_missing=lambda a: requests.append(a) or True)
                self.assertEqual(len(frame), 2)
                self.assertEqual(audit["missing_dates"], [])
                self.assertEqual(audit["calendar_conflict_dates"], ["2020-01-07"])
                self.assertEqual(audit["row_issues"][0]["evidence"]["volume"], "0.0")
                self.assertEqual(audit["coverage_ratio"], 1.0)
                self.assertEqual(audit["data_quality_status"], "annotated")
                self.assertEqual(self.download_calls, 2 if policy == "retry_then_skip_annotated" else 1)
                self.assertEqual(len(requests), int(policy == "ask_each_time"))
        with self.assertRaisesRegex(YFinanceDataError, "not approved"):
            self.fetch("ask_each_time", confirm_missing=lambda _: False)
        pd.testing.assert_frame_equal(self.raw, original)

    def test_mp10_reported_2016_rows_adjusted_research(self):
        from backend.research.indicator_research import build_observations
        days = pd.date_range("2016-07-07", "2016-09-29", freq="D")
        conflicts = ["2016-07-08", "2016-09-27", "2016-09-28"]
        labels = days.strftime("%Y-%m-%d")
        trading = (days.dayofweek < 5) & ~labels.isin(conflicts)
        cal = {"days": {d: {"status": "trading" if t else "closed"}
                        for d, t in zip(labels, trading)}}
        observations = days[trading | labels.isin(conflicts)]
        raw = pd.DataFrame({"Open": 160., "High": 165., "Low": 159.,
                            "Close": 164., "Volume": 100., "Adj Close": 128.},
                           index=observations)
        for d, price, adj in zip(conflicts, (164.5, 183.5, 183.5),
                               (128.62326049804688, 143.47947692871094, 143.47947692871094)):
            raw.loc[d, ["Open", "High", "Low", "Close", "Volume", "Adj Close"]] = [price]*4+[0., adj]
        def adapt(data, *args, **kwargs):
            output = data.copy()
            output["trading_date"] = output["timestamp"].dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d")
            return output
        with patch("yfinance.download", return_value=raw), \
             patch("backend.market.yfinance_backtest.fetch_market_calendar", return_value=cal), \
             patch("backend.market.yfinance_backtest.prepare_daily_backtest_bars", side_effect=adapt):
            frame, audit = download_twse_snapshot("2330.TW", days[0].date(), days[-1].date(),
                 missing_data_policy="skip_annotated", include_adjusted_close=True,
                 today=lambda: date(2016, 9, 30))
        self.assertEqual(audit["calendar_conflict_dates"], conflicts)
        self.assertEqual(audit["missing_dates"], [])
        self.assertEqual(audit["coverage_ratio"], 1.0)
        self.assertEqual(len(frame), int(trading.sum()))
        result = build_observations("2330.TW", frame, audit, (2,), (1,), "adjusted", True, "python")
        self.assertEqual(len(result), len(frame))
        self.assertFalse(result["Date"].isin(conflicts).any())
        self.assertTrue(result["Forward_1D"].iloc[:-1].notna().all())

    def test_mp10_invalid_rows_all_policies(self):
        original = self.raw.copy(deep=True)
        for kind, value in (("partial_missing", float("nan")), ("invalid_numeric", float("inf")), ("invalid_ohlcv", -1.0)):
            self.raw = original.copy(deep=True)
            self.raw.iloc[1, 3] = value
            self.assert_rejected("strict", "2020-01-07")
            for policy in ("skip_annotated", "retry_then_skip_annotated", "ask_each_time"):
                with self.subTest(kind=kind, policy=policy):
                    frame, audit = self.fetch(policy, confirm_missing=lambda _: True)
                    self.assertEqual(len(frame), 2)
                    self.assertEqual(audit["missing_dates"], ["2020-01-07"])
                    self.assertEqual(audit["row_issues"][0]["code"], kind)
                    self.assertEqual(self.download_calls, 2 if policy == "retry_then_skip_annotated" else 1)

    def test_mp10_structural_ambiguity_not_silently_skipped(self):
        original = self.raw.copy(deep=True)
        self.raw.index = pd.to_datetime(["2020-01-06", "2020-01-06", "2020-01-08"])
        for policy in ("strict", "skip_annotated", "retry_then_skip_annotated", "ask_each_time"):
            with self.subTest(policy=policy):
                with self.assertRaises(YFinanceDataError):
                    self.fetch(policy, confirm_missing=lambda _: True)
                self.assertEqual(self.adapter_calls, 0)
        self.raw = original
        del self.calendar["days"]["2020-01-07"]
        with self.assertRaises(YFinanceDataError):
            self.fetch("skip_annotated")

    def test_r06_13_date_truncation(self):

        self.raw = self.raw.iloc[:2].copy()

        del self.calendar["days"][
            "2020-01-08"
        ]

        frame, audit = self.fetch(
            end=date(2020, 1, 10),
            today=lambda: date(2020, 1, 8),
        )

        self.assertEqual(len(frame), 2)

        self.assertEqual(
            audit["requested_end_inclusive"],
            "2020-01-10",
        )

        self.assertEqual(
            audit["effective_end_inclusive"],
            "2020-01-07",
        )

        self.assertEqual(
            self.download_arguments.kwargs["end"],
            "2020-01-08",
        )

        self.assertTrue(
            audit["truncation_reason"]
        )

        self.assertEqual(
            audit["missing_dates"],
            [],
        )


    def test_r06_14_input_isolation(self):

        from copy import deepcopy

        self.blank(-1)

        original = self.raw.copy(
            deep=True
        )

        calendar = deepcopy(
            self.calendar
        )

        frame, audit = self.fetch(
            "skip_annotated"
        )

        pd.testing.assert_frame_equal(
            self.raw,
            original,
        )

        self.assertEqual(
            self.calendar,
            calendar,
        )

        frame.loc[0, "close"] = 999.0

        pd.testing.assert_frame_equal(
            self.raw,
            original,
        )

        self.assertEqual(
            self.calendar,
            calendar,
        )


    def test_r06_15_retry_missing(self):

        self.blank(-1)

        frame, audit = self.fetch(
            "retry_then_skip_annotated"
        )

        self.assertEqual(len(frame), 2)
        self.assertEqual(self.download_calls, 2)
        self.assertEqual(audit["retry_count"], 1)
        self.assertEqual(audit["missing_count"], 1)
        self.assertEqual(
            audit["missing_data_policy"],
            "retry_then_skip_annotated",
        )

    def test_r06_16_retry_complete(self):

        frame, audit = self.fetch(
            "retry_then_skip_annotated"
        )

        self.assertEqual(len(frame), 3)
        self.assertEqual(self.download_calls, 1)
        self.assertEqual(audit["retry_count"], 0)

    def test_r06_17_ask_requires_callback(self):

        with self.assertRaisesRegex(
            YFinanceDataError,
            "confirmation callback",
        ):
            self.fetch("ask_each_time")

        self.assertEqual(self.download_calls, 0)

    def test_r06_18_ask_approved(self):

        self.blank(-1)
        requests = []

        def confirm(audit):
            requests.append(audit["missing_dates"])
            return True

        frame, audit = self.fetch(
            "ask_each_time",
            confirm_missing=confirm,
        )

        self.assertEqual(len(frame), 2)
        self.assertEqual(
            requests,
            [["2020-01-08"]],
        )
        self.assertIs(audit["confirmation"], True)

    def test_r06_19_ask_rejected(self):

        self.blank(-1)

        with self.assertRaisesRegex(
            YFinanceDataError,
            "not approved",
        ):
            self.fetch(
                "ask_each_time",
                confirm_missing=lambda audit: False,
            )

    def test_r06_20_retry_provider_failure(self):

        with (
            patch(
                "yfinance.download",
                side_effect=[
                    TimeoutError("fixture timeout"),
                    self.raw,
                ],
            ) as download,
            patch(
                "backend.market.yfinance_backtest.fetch_market_calendar",
                return_value=self.calendar,
            ),
            patch(
                "backend.market.yfinance_backtest.prepare_daily_backtest_bars",
                side_effect=lambda data, *a, **k: data,
            ),
        ):
            frame, audit = download_twse_snapshot(
                "2330.TW",
                self.start,
                self.end,
                missing_data_policy="retry_then_skip_annotated",
            )

        self.assertEqual(len(frame), 3)
        self.assertEqual(download.call_count, 2)
        self.assertEqual(audit["retry_count"], 1)
        self.assertEqual(len(audit["retry_errors"]), 1)

class MarketPolicyIntegrationTests(unittest.TestCase):
    def test_global_and_environment_policy_context(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json
        from backend.settings.app_settings import AppSettings
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manager = AppSettings(root)
            manager.save_global({"market": {"missing_data_policy": "skip_annotated"}})
            self.assertEqual(manager.market_policy_context()[0], "skip_annotated")
            self.assertTrue(manager.market_policy_context()[1].startswith("global:"))
            (root / "env.json").write_text(json.dumps(
                {"market": {"missing_data_policy": "retry_then_skip_annotated"}}
            ), encoding="utf-8")
            manager.select_environment("env.json")
            self.assertEqual(manager.market_policy_context()[0], "retry_then_skip_annotated")
            self.assertTrue(manager.market_policy_context()[1].startswith("application_environment:"))
            self.assertEqual(manager.market_policy_context(override="strict"),
                             ("strict", "backtest_environment"))

    def test_coverage_shared_policy(self):
        from backend.backtest.backtest_market_adapter import daily_coverage_audit, apply_daily_missing_policy
        cal = {"days": {
            "2020-01-06": {"status": "trading"},
            "2020-01-07": {"status": "trading"},
            "2020-01-08": {"status": "closed"},
        }}
        for policy in ("strict", "skip_annotated", "retry_then_skip_annotated", "ask_each_time"):
            audit = daily_coverage_audit(["2020-01-06"], cal, date(2020,1,6), date(2020,1,8),
                policy=policy, source="fixture", instrument="TWSE:2330")
            self.assertEqual(audit["missing_dates"], ["2020-01-07"])
            self.assertEqual(audit["coverage_ratio"], 0.5)
            if policy == "strict":
                with self.assertRaises(ValueError):
                    apply_daily_missing_policy(audit)
            else:
                self.assertIs(apply_daily_missing_policy(audit, lambda _: True), audit)
                if policy == "ask_each_time":
                    with self.assertRaises(ValueError):
                        apply_daily_missing_policy(audit, lambda _: False)

    def test_stock_research_uses_one_download_and_policy(self):
        from backend.research.stock_research import load_research_prices
        snapshot = pd.DataFrame({"trading_date": ["2020-01-06", "2020-01-07"],
                                 "adj_close": [10.0, 11.0]})
        audit = {"missing_dates": [], "coverage_ratio": 1.0}
        with patch("backend.research.stock_research.download_twse_snapshot",
                   return_value=(snapshot, audit)) as fetch:
            prices, metadata = load_research_prices("2330.TW", date(2020,1,6), date(2020,1,7),
                missing_data_policy="skip_annotated", policy_source="fixture")
            self.assertEqual(prices.tolist(), [10., 11.])
            self.assertEqual(fetch.call_count, 1)
            self.assertTrue(fetch.call_args.kwargs["include_adjusted_close"])
            self.assertEqual(fetch.call_args.kwargs["missing_data_policy"], "skip_annotated")
            self.assertEqual(fetch.call_args.kwargs["policy_source"], "fixture")
            self.assertEqual(metadata["market_audit"], audit)
        with patch("backend.research.stock_research.download_twse_snapshot",
                   return_value=(snapshot, {"missing_dates":["2020-01-07"]})):
            with self.assertRaisesRegex(ValueError, "consecutive sessions"):
                load_research_prices("2330.TW", date(2020,1,6), date(2020,1,8),
                                     missing_data_policy="skip_annotated")

    def test_sqlite_and_csv_policy(self):
        from frontend.pages.backtest_page import load_ioc_sqlite_bars, audit_csv_daily_bars
        frame = pd.DataFrame({
            "instrument_id":["TWSE:2330"]*2, "interval":["1d"]*2,
            "timestamp":pd.to_datetime(["2020-01-05T16:00:00Z","2020-01-07T16:00:00Z"],utc=True),
            "open":[10.,11.], "high":[12.,13.], "low":[9.,10.],
            "close":[11.,12.], "volume":[100.,200.],
        })
        cal = {"days":{day:{"status":"trading"} for day in
                        ("2020-01-06","2020-01-07","2020-01-08")}}
        module = "frontend.pages.backtest_page"
        with patch(module+".query_market_data",return_value=frame), \
             patch(module+".fetch_market_calendar",return_value=cal), \
             patch(module+".prepare_daily_backtest_bars",side_effect=lambda data, **kw:data):
            with self.assertRaises(ValueError):
                load_ioc_sqlite_bars("a.db","TWSE:2330","fixture","b",
                                     missing_data_policy="strict")
            audit = {}
            result,_ = load_ioc_sqlite_bars("a.db","TWSE:2330","fixture","b",
                          missing_data_policy="skip_annotated",audit_out=audit)
            self.assertEqual(len(result),2)
            self.assertEqual(audit["missing_dates"],["2020-01-07"])
            with self.assertRaises(ValueError):
                audit_csv_daily_bars(frame,"TWSE:2330",missing_data_policy="strict",policy_source="test")
            result = audit_csv_daily_bars(frame,"TWSE:2330",missing_data_policy="ask_each_time",
                          policy_source="test",confirm_missing=lambda _:True)
            self.assertEqual(result["missing_dates"],["2020-01-07"])
            result = audit_csv_daily_bars(frame.drop(columns=["interval"]),"TWSE:2330",
                          missing_data_policy="strict",policy_source="test")
            self.assertEqual(result["calendar_validation"],"unverified")

    def test_mp10_sqlite_csv_closed_and_invalid_rows(self):
        from frontend.pages.backtest_page import load_ioc_sqlite_bars, audit_csv_daily_bars
        frame = pd.DataFrame({
            "instrument_id": ["TWSE:2330"]*4, "interval": ["1d"]*4,
            "timestamp": pd.date_range("2020-01-05T16:00:00Z", periods=4, freq="D"),
            "open": [10., 12., 11., 13.], "high": [12., 12., 13., 14.],
            "low": [9., 12., 10., 12.], "close": [11., 12., -1., 13.],
            "volume": [100., 0., 200., 300.],
        })
        cal = {"days": {day: {"status": "closed" if day.endswith("07") else "trading"}
                        for day in ("2020-01-06", "2020-01-07", "2020-01-08", "2020-01-09")}}
        mod = "frontend.pages.backtest_page"
        with patch(mod+".query_market_data", return_value=frame), \
             patch(mod+".fetch_market_calendar", return_value=cal), \
             patch(mod+".prepare_daily_backtest_bars", side_effect=lambda data, **kw: data):
            for policy in ("strict", "skip_annotated", "retry_then_skip_annotated", "ask_each_time"):
                for source in ("sqlite", "csv"):
                    with self.subTest(policy=policy, source=source):
                        audit, filtered, requests = {}, [], []
                        def confirm(a):
                            requests.append(a)
                            return True
                        def run():
                            if source == "sqlite":
                                result, _ = load_ioc_sqlite_bars("a.db", "TWSE:2330", "fixture", "b",
                                    missing_data_policy=policy, audit_out=audit, confirm_missing=confirm)
                                return result
                            audit.update(audit_csv_daily_bars(frame, "TWSE:2330", missing_data_policy=policy,
                                policy_source="test", confirm_missing=confirm, filtered_out=filtered))
                            return filtered[0]
                        if policy == "strict":
                            with self.assertRaises(ValueError):
                                run()
                        else:
                            result = run()
                            self.assertEqual(result["close"].tolist(), [11., 13.])
                            self.assertEqual(audit["calendar_conflict_dates"], ["2020-01-07"])
                            self.assertEqual(audit["invalid_row_dates"], ["2020-01-08"])
                            self.assertEqual(audit["missing_dates"], ["2020-01-08"])
                            self.assertEqual(audit["retry_count"], 0)
                            self.assertEqual(len(requests), int(policy == "ask_each_time"))
        self.assertEqual(len(frame), 4)

    def test_batch_result_and_plan_contract(self):
        from backend.backtest.backtest_task_plan import BacktestTaskGenerator, BacktestTaskResult
        from dataclasses import replace
        plan = BacktestTaskGenerator().generate(
            instruments=["TWSE:2330","TWSE:2317"],
            strategies=[{"strategy_key":"buy_and_hold","parameter_sets":[{"quantity":100}]}],
            settings={"initial_cash":"1000000","commission_rate":"0","sell_tax_rate":"0",
                      "backend":"python","result_mode":"full","allow_backend_fallback":False,
                      "verify_signals":False,"legacy_full_result":False},
        )
        task = plan.tasks[0]
        failure = BacktestTaskResult(task=task,result=None,error="fixture failure")
        self.assertFalse(failure.success)
        self.assertEqual(failure.task_id, task.task_id)
        self.assertEqual(failure.instrument,task.instrument)
        subset = replace(plan,tasks=tuple(plan.tasks[:1]) if isinstance(plan.tasks,tuple) else list(plan.tasks[:1]))
        self.assertEqual(subset.task_count,1)

    def test_no_hardcoded_policy_at_production_download_calls(self):
        import ast
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for folder in ("backend","frontend"):
            for path in (root/folder).rglob("*.py"):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
                    if not isinstance(node,ast.Call):
                        continue
                    fn = node.func
                    name = fn.id if isinstance(fn,ast.Name) else getattr(fn,"attr",None)
                    if name not in ("download_twse_snapshot","load_ioc_sqlite_bars"):
                        continue
                    value = next((kw.value for kw in node.keywords if kw.arg=="missing_data_policy"),None)
                    self.assertIsNotNone(value,f"Missing policy: {path}:{node.lineno}")
                    self.assertFalse(isinstance(value,ast.Constant),f"Hardcoded policy: {path}:{node.lineno}")



class FormulaEnvironmentTests(unittest.TestCase):
    def test_formula_environment_roundtrip_and_reject_external(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from backend.research.indicator_research import (
            default_formula_specs, save_formula_environment, load_formula_environment, validate_formula_specs)
        from openpyxl import load_workbook
        specs = default_formula_specs((5,9), (5,))
        config = dict(symbols='2330.TW,0050.TW',start='2020-01-02',end='2020-01-20',basis='raw')
        with TemporaryDirectory() as folder:
            file = Path(folder)/'env.xlsx'
            save_formula_environment(file,config,specs)
            self.assertEqual(load_formula_environment(file),(config,specs))
            wb = load_workbook(file)
            try:
                self.assertEqual(wb['Formulas']['B2'].data_type,'s')
            finally:
                wb.close()
        for formula in ('=Other!C10001', '=INDIRECT("C10001")', '=[external.xlsx]Sheet1!C10001', '=C$10001', '=I10001'):
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                validate_formula_specs([('bad',formula)])

    def test_formula_missing_window_and_symbol_isolation(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from backend.research.indicator_research import save_formula_export
        from openpyxl import load_workbook
        from datetime import datetime
        frame = pd.DataFrame({'Date':['2020-01-02','2020-01-06','2020-01-07'],
            'Symbol':['0050.TW']*3, 'Close':[11.,12.,13.], 'Open':[10.,11.,12.],
            'High':[12.,13.,14.], 'Low':[9.,10.,11.], 'Volume':[100.,200.,300.]})
        records = [dict(symbol=s,frame=frame,audit={'missing_dates':['2020-01-03']},error='') for s in ('0050.TW','2330.TW')]
        specs = [('MA2','=AVERAGE(C10000:C10001)'),('Future1','=C10002/C10001-1')]
        with TemporaryDirectory() as folder:
            result = save_formula_export(records,folder,{'price_basis':'raw'},specs)
            self.assertEqual(result['rows'],6)
            self.assertEqual(result['worksheet_rows'],8)
            self.assertIsNone(result['common_valid_rows'])
            path = Path(result['directory'])/'research_data.xlsx'
            wb = load_workbook(path,data_only=False)
            try:
                for name in ('0001_0050.TW','0002_2330.TW'):
                    ws = wb[name]
                    self.assertEqual(ws['A3'].value,datetime(2020,1,3))
                    self.assertEqual(ws['H3'].value,0)
                    self.assertIsNone(ws['C3'].value)
                    self.assertIsNone(ws['I2'].value)
                    self.assertEqual(ws['I4'].value,'=IF(COUNTIF($H3:$H4,1)=2,AVERAGE(C3:C4),"")')
                    self.assertEqual(ws['J2'].value,'=IF(COUNTIF($H2:$H3,1)=2,C3/C2-1,"")')
                    self.assertIsNone(ws['J5'].value)
                    self.assertEqual(ws['K4'].data_type,'f')
                self.assertEqual(wb.calculation.calcMode,'auto')
            finally:
                wb.close()
            self.assertTrue((Path(result['directory'])/'metadata.json').exists())

    def test_xlsx_values_and_legacy_export(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from backend.research.indicator_research import write_table_xlsx, save_export
        from openpyxl import load_workbook
        with TemporaryDirectory() as folder:
            file = Path(folder)/'values.xlsx'
            frame = pd.DataFrame({'text':['=1+1'],'number':[1.5],'time':[pd.Timestamp('2020-01-02T00:00:00Z')]})
            write_table_xlsx(frame,file)
            wb = load_workbook(file)
            try:
                self.assertEqual(wb.active['A2'].data_type,'s')
                self.assertEqual(wb.active['B2'].value,1.5)
                self.assertIn('+00:00',wb.active['C2'].value)
            finally:
                wb.close()
            result = save_export([dict(symbol='0050.TW',frame=pd.DataFrame({'CommonValid':[True,False]}),audit={},error='')],folder,{})
            self.assertEqual(result['common_valid_rows'],1)
            self.assertTrue(all(x.endswith('.xlsx') for x in result['files']))
