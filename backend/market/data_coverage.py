"""
Data Coverage Analyzer

分析市場資料的時間涵蓋範圍及待補充區間。

不負責資料下載、資料庫操作及市場交易日判定。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd


COVERAGE_VERSION = "1.1.0"


def analyze_intervals(
    start: str,
    end: str,
    intervals: list[dict],
) -> dict[str, Any]:
    """
    分析任意數量的時間涵蓋區間。

    所有區間採用左閉右開 [start, end)。

    @debug
    """

    start_time = pd.Timestamp(start)
    end_time = pd.Timestamp(end)

    if start_time >= end_time:
        raise ValueError("Invalid requested range.")

    ranges = []

    for interval in intervals:

        left = pd.Timestamp(interval["start"])
        right = pd.Timestamp(interval["end"])

        if left >= right:
            raise ValueError("Invalid interval.")

        left = max(left, start_time)
        right = min(right, end_time)

        if left < right:
            ranges.append((left, right))

    ranges.sort()

    merged = []

    for left, right in ranges:

        if not merged or left > merged[-1][1]:
            merged.append([left, right])

        else:
            merged[-1][1] = max(
                merged[-1][1], right
            )

    gaps = []
    cursor = start_time

    for left, right in merged:

        if cursor < left:
            gaps.append((cursor, left))

        cursor = max(cursor, right)

    if cursor < end_time:
        gaps.append((cursor, end_time))

    def serialize(items):
        return [
            {
                "start": left.isoformat(),
                "end": right.isoformat(),
            }
            for left, right in items
        ]

    return {
        "requested_start": start,
        "requested_end": end,
        "covered_ranges": serialize(merged),
        "missing_ranges": serialize(gaps),
        "segment_count": len(merged),
        "gap_count": len(gaps),
        "fully_covered": not gaps,
    }


def analyze_coverage(
    data: pd.DataFrame,
    start: str,
    end: str,
    market_timezone: str = "Asia/Taipei",
    expected_dates: list[str] | None = None,
) -> dict[str, Any]:
    """
    分析指定期間內的市場資料涵蓋範圍。

    start 包含當日，end 不包含當日。
    data 應為單一商品及單一行情頻率的資料。

    @debug
    """

    start_date = date.fromisoformat(start)
    end_date = date.fromisoformat(end)

    if start_date >= end_date:
        raise ValueError("Invalid requested range.")

    if not isinstance(data, pd.DataFrame):
        raise TypeError("Data must be a DataFrame.")

    if "timestamp" not in data.columns:
        raise ValueError("Missing timestamp column.")

    for column in ("instrument_id", "interval"):
        if column in data.columns:
            if data[column].nunique() > 1:
                raise ValueError(
                    f"Multiple values found in {column}."
                )

    observed_dates = set()

    for value in data["timestamp"]:

        timestamp = pd.Timestamp(value)

        if pd.isna(timestamp):
            raise ValueError("Invalid timestamp.")

        if timestamp.tzinfo is None:
            raise ValueError(
                "Timestamp must include timezone."
            )

        local_date = timestamp.tz_convert(
            market_timezone
        ).date()

        if start_date <= local_date < end_date:
            observed_dates.add(local_date)

    intervals = [
        {
            "start": day.isoformat(),
            "end": (
                day + timedelta(days=1)
            ).isoformat(),
        }
        for day in sorted(observed_dates)
    ]

    analysis = analyze_intervals(
        start=start,
        end=end,
        intervals=intervals,
    )

    missing_dates = None

    if expected_dates is not None:

        expected = {
            date.fromisoformat(value)
            for value in expected_dates
        }

        expected = {
            day for day in expected
            if start_date <= day < end_date
        }

        missing_dates = sorted(
            day.isoformat()
            for day in expected - observed_dates
        )

    return {
        "requested_start": start,
        "requested_end": end,

        "coverage_start": (
            min(observed_dates).isoformat()
            if observed_dates else None
        ),

        "coverage_end": (
            max(observed_dates).isoformat()
            if observed_dates else None
        ),

        "observed_days": len(observed_dates),
        "covered_ranges": analysis["covered_ranges"],
        "candidate_ranges": [
            {
                "start": pd.Timestamp(item["start"]).date().isoformat(),
                "end": pd.Timestamp(item["end"]).date().isoformat(),
            }
            for item in analysis["missing_ranges"]
        ],
        "segment_count": analysis["segment_count"],
        "gap_count": analysis["gap_count"],

        "missing_trading_dates": missing_dates,

        "completeness_verified": (
            expected_dates is not None
        ),

        "complete": (
            not missing_dates
            if expected_dates is not None
            else None
        ),

        "resolution": "day",
    }


def get_coverage_info() -> dict[str, Any]:
    """
    取得資料涵蓋範圍分析器資訊。

    @debug
    """

    return {
        "module": "data_coverage",
        "version": COVERAGE_VERSION,

        "supported_features": [
            "multiple_intervals",
            "interval_merging",
            "overlapping_intervals",
            "discontinuous_intervals",
            "internal_gap_detection",
            "external_gap_detection",
            "timezone_conversion",
            "expected_date_comparison",
        ],

        "limitations": [
            "尚未整合市場交易日曆",
            "尚未整合商品上市及下市資訊",
            "尚未整合歷史下載紀錄",
            "行情完整性分析目前僅支援日級解析度",
        ],
    }
