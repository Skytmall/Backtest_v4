"""
Exchange Calendar Provider

使用 exchange_calendars 提供市場交易日曆，
並轉換為系統統一的 Market Calendar 格式。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from importlib.metadata import version
from typing import Any

import exchange_calendars as xcals
import pandas as pd

from backend.market.market_calendar import create_market_calendar


PROVIDER_NAME = "exchange_calendars"
PROVIDER_VERSION = "1.0.0"


def list_exchange_calendars() -> list[str]:
    """
    列出外部函式庫支援的市場日曆。

    @debug
    """

    return sorted(xcals.get_calendar_names())


def fetch_market_calendar(
    market: str,
    exchange_code: str,
    start: str,
    end: str,
) -> dict[str, Any]:
    """
    取得指定期間的市場交易日曆。

    start：包含起始日期。
    end：不包含結束日期。

    @debug
    """

    start_date = date.fromisoformat(start)
    end_date = date.fromisoformat(end)

    if start_date >= end_date:
        raise ValueError("Invalid calendar date range.")

    if exchange_code not in xcals.get_calendar_names():
        raise ValueError(
            f"Unknown exchange code: {exchange_code}"
        )

    # 建立日曆時預留日期範圍，
    # 避免查詢區間首尾為休市日的問題。
    calendar = xcals.get_calendar(
        exchange_code,
        start=(start_date - timedelta(days=14)).isoformat(),
        end=(end_date + timedelta(days=14)).isoformat(),
    )

    market_timezone = str(calendar.tz)

    trading_days = []
    closed_days = []

    schedule = calendar.schedule

    trading_dates = set()

    for label, row in schedule.iterrows():

        trading_date = label.date()

        if not start_date <= trading_date < end_date:
            continue

        trading_dates.add(trading_date)

        open_time = row["open"]
        close_time = row["close"]

        break_start = row["break_start"]
        break_end = row["break_end"]

        if pd.isna(break_start) != pd.isna(break_end):
            raise ValueError("Incomplete session break.")

        if pd.notna(break_start):

            sessions = [
                {
                    "open": open_time.isoformat(),
                    "close": break_start.isoformat(),
                },
                {
                    "open": break_end.isoformat(),
                    "close": close_time.isoformat(),
                },
            ]

        else:

            sessions = [{
                "open": open_time.isoformat(),
                "close": close_time.isoformat(),
            }]

        trading_days.append({
            "date": trading_date.isoformat(),
            "sessions": sessions,
        })

    current_date = start_date

    while current_date < end_date:

        if current_date not in trading_dates:

            closed_days.append(
                current_date.isoformat()
            )

        current_date += timedelta(days=1)

    result = create_market_calendar(
        market=market,
        market_timezone=market_timezone,
        trading_days=trading_days,
        closed_days=closed_days,
    )

    result["provenance"] = {
        "provider": PROVIDER_NAME,
        "provider_version": PROVIDER_VERSION,
        "library_version": version("exchange_calendars"),
        "source": "exchange_calendars",
        "exchange_code": exchange_code,
        "retrieved_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "start": start,
        "end": end,
    }

    return result


def get_provider_info() -> dict[str, Any]:
    """
    取得交易日曆供應者資訊。

    @debug
    """

    return {
        "provider": PROVIDER_NAME,
        "version": PROVIDER_VERSION,
        "library_version": version("exchange_calendars"),

        "supported_features": [
            "multiple_markets",
            "historical_calendar",
            "trading_sessions",
            "session_breaks",
            "market_holidays",
            "timezone_conversion",
            "source_traceability",
        ],

        "limitations": [
            "依賴外部函式庫的日曆正確性",
            "不保證包含所有歷史臨時休市紀錄",
            "不提供歷史日曆版本追蹤",
        ],
    }