"""
Market Calendar

管理市場交易日期、交易時段及休市資訊。

不負責：
    1. 下載交易日曆。
    2. 推進模擬時間。
    3. 判定金融商品是否可交易。
    4. 市場行情下載及儲存。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd


CALENDAR_VERSION = "1.0.0"


# ==================================================
# 基礎工具
# ==================================================

def _parse_date(value: str) -> date:
    """解析標準日期格式。"""

    return date.fromisoformat(value)


def _parse_timestamp(
    value: str,
    market_timezone: str,
) -> pd.Timestamp:
    """解析具有時區資訊的時間。"""

    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError("Invalid timestamp.")

    if timestamp.tzinfo is None:
        raise ValueError(
            "Timestamp must include timezone."
        )

    return timestamp.tz_convert(market_timezone)


# ==================================================
# 交易時段驗證
# ==================================================

def _validate_sessions(
    sessions: list[dict],
    market_timezone: str,
) -> list[dict]:
    """驗證及排序交易時段。"""

    if not isinstance(sessions, list):
        raise TypeError("Sessions must be a list.")

    parsed = []

    for session in sessions:

        opening = _parse_timestamp(
            session["open"],
            market_timezone,
        )

        closing = _parse_timestamp(
            session["close"],
            market_timezone,
        )

        if opening >= closing:
            raise ValueError("Invalid trading session.")

        parsed.append((opening, closing))

    parsed.sort(key=lambda item: item[0])

    previous_close = None

    for opening, closing in parsed:

        if previous_close is not None:

            if opening < previous_close:
                raise ValueError(
                    "Overlapping trading sessions."
                )

        previous_close = closing

    return [
        {
            "open": opening.isoformat(),
            "close": closing.isoformat(),
        }
        for opening, closing in parsed
    ]


# ==================================================
# 建立交易日曆
# ==================================================

def create_market_calendar(
    market: str,
    market_timezone: str,
    trading_days: list[dict],
    closed_days: list[str] | None = None,
) -> dict[str, Any]:
    """
    建立標準化市場交易日曆。

    trading_days:
        每筆包含 date 及 sessions。

    closed_days:
        已確認的休市日期。

    未提供的日期視為未知。

    @debug
    """

    if not isinstance(market, str) or not market.strip():
        raise ValueError("Invalid market name.")

    ZoneInfo(market_timezone)

    days = {}
    all_sessions = []

    for record in trading_days:

        day = _parse_date(record["date"]).isoformat()

        if day in days:
            raise ValueError(
                f"Duplicate calendar date: {day}"
            )

        sessions = _validate_sessions(
            record["sessions"],
            market_timezone,
        )

        if not sessions:
            raise ValueError(
                f"Trading day has no sessions: {day}"
            )

        days[day] = {
            "status": "trading",
            "sessions": sessions,
        }

        all_sessions.extend(sessions)

    # 檢查不同交易日期之間的時段是否重疊
    _validate_sessions(
        all_sessions,
        market_timezone,
    )

    for value in closed_days or []:

        day = _parse_date(value).isoformat()

        if day in days:
            raise ValueError(
                f"Duplicate or conflicting date: {day}"
            )

        days[day] = {
            "status": "closed",
            "sessions": [],
        }

    return {
        "market": market,
        "timezone": market_timezone,
        "calendar_version": CALENDAR_VERSION,
        "days": dict(sorted(days.items())),
    }


# ==================================================
# 日期狀態查詢
# ==================================================

def get_day_status(
    calendar: dict,
    day: str,
) -> str:
    """
    取得指定日期的市場狀態。

    trading：交易日
    closed：休市日
    unknown：未知日期

    @debug
    """

    day = _parse_date(day).isoformat()

    record = calendar["days"].get(day)

    if record is None:
        return "unknown"

    return record["status"]


def get_trading_sessions(
    calendar: dict,
    day: str,
) -> list[dict]:
    """
    取得指定交易日期的交易時段。

    未知日期不得直接視為休市。

    @debug
    """

    day = _parse_date(day).isoformat()

    record = calendar["days"].get(day)

    if record is None:
        raise ValueError(
            f"Unknown calendar date: {day}"
        )

    return [
        session.copy()
        for session in record["sessions"]
    ]


# ==================================================
# 日期範圍分析
# ==================================================

def query_calendar(
    calendar: dict,
    start: str,
    end: str,
) -> dict[str, Any]:
    """
    查詢指定期間的交易日及休市日。

    start 包含當日。
    end 不包含當日。

    @debug
    """

    cursor = _parse_date(start)
    end_date = _parse_date(end)

    if cursor >= end_date:
        raise ValueError("Invalid calendar range.")

    trading_dates = []
    closed_dates = []
    unknown_dates = []

    while cursor < end_date:

        day = cursor.isoformat()

        status = get_day_status(
            calendar,
            day,
        )

        if status == "trading":
            trading_dates.append(day)

        elif status == "closed":
            closed_dates.append(day)

        elif status == "unknown":
            unknown_dates.append(day)

        else:
            raise ValueError(
                f"Invalid calendar status: {status}"
            )

        cursor += timedelta(days=1)

    return {
        "market": calendar["market"],
        "timezone": calendar["timezone"],

        "start": start,
        "end": end,

        "trading_dates": trading_dates,
        "closed_dates": closed_dates,
        "unknown_dates": unknown_dates,

        "trading_day_count": len(trading_dates),
        "closed_day_count": len(closed_dates),
        "unknown_day_count": len(unknown_dates),

        "fully_known": not unknown_dates,
    }


# ==================================================
# 預期交易日期
# ==================================================

def get_expected_dates(
    calendar: dict,
    start: str,
    end: str,
) -> list[str]:
    """
    取得完整且已知的預期市場交易日期。

    若存在未知日期，拒絕回傳不完整結果。

    @debug
    """

    result = query_calendar(
        calendar=calendar,
        start=start,
        end=end,
    )

    if not result["fully_known"]:
        raise ValueError(
            "Calendar contains unknown dates."
        )

    return result["trading_dates"]


# ==================================================
# 模組資訊
# ==================================================

def get_calendar_info() -> dict[str, Any]:
    """
    取得市場交易日曆模組資訊。

    @debug
    """

    return {
        "module": "market_calendar",
        "version": CALENDAR_VERSION,

        "supported_features": [
            "multiple_markets",
            "market_timezone",
            "multiple_trading_sessions",
            "overnight_sessions",
            "discontinuous_trading_days",
            "closed_day_management",
            "unknown_date_detection",
            "session_overlap_validation",
            "calendar_range_query",
            "expected_trading_dates",
        ],

        "limitations": [
            "尚未接入交易日曆資料供應商",
            "尚未支援交易日曆永久儲存",
            "尚未管理交易日曆歷史版本",
            "不判定個別金融商品的交易狀態",
        ],
    }