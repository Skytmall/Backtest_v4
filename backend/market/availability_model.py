"""
Availability Model

建立市場資訊的可取得時間模型。

不負責：
    1. 市場資料下載。
    2. 資訊隔離。
    3. 歷史資料版本選擇。
    4. 模擬時間推進。
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.market.market_calendar import get_trading_sessions


MODEL_VERSION = "1.0.0"


def _normalize_timestamp(value: Any) -> pd.Timestamp:
    """將有效時間轉換為 UTC。"""

    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError("Invalid timestamp.")

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must include timezone.")

    return timestamp.tz_convert("UTC")


# ==================================================
# 建立收盤時間索引
# ==================================================

def _build_close_index(
    calendar: dict,
) -> dict[str, pd.Timestamp]:
    """建立交易日期與市場收盤時間的對應關係。"""

    result = {}

    for day, record in calendar["days"].items():

        if record["status"] != "trading":
            continue

        sessions = get_trading_sessions(
            calendar=calendar,
            day=day,
        )

        closing = max(
            _normalize_timestamp(session["close"])
            for session in sessions
        )

        result[day] = closing

    return result


# ==================================================
# 日線資訊可取得時間
# ==================================================

def assign_daily_availability(
    data: pd.DataFrame,
    calendars: list[dict],
    delay_seconds: int = 0,
) -> pd.DataFrame:
    """
    根據市場收盤時間建立日線資訊可取得時間。

    delay_seconds:
        收盤後的額外資訊發布延遲。

    保留既有 available_at，
    僅對未知時間建立模型推估值。

    @debug
    """

    if not isinstance(data, pd.DataFrame):
        raise TypeError("Data must be a DataFrame.")

    if data.columns.duplicated().any():
        raise ValueError("Duplicate column names.")

    if type(delay_seconds) is not int or delay_seconds < 0:
        raise ValueError("Invalid publication delay.")

    required = (
        "instrument_id",
        "timestamp",
        "interval",
    )

    for column in required:
        if column not in data.columns:
            raise ValueError(f"Missing column: {column}")

    if not data["interval"].eq("1d").all():
        raise ValueError("Only daily data is supported.")

    frame = data.copy(deep=True)

    calendar_index = {}

    for calendar in calendars:

        market = calendar["market"]

        if market in calendar_index:
            raise ValueError(
                f"Duplicate market calendar: {market}"
            )

        calendar_index[market] = {
            "timezone": calendar["timezone"],
            "closes": _build_close_index(calendar),
        }

    frame["timestamp"] = pd.to_datetime(
        frame["timestamp"].map(_normalize_timestamp),
        utc=True,
    )

    if "available_at" not in frame.columns:

        frame["available_at"] = pd.Series(
            pd.NaT,
            index=frame.index,
            dtype="datetime64[ns, UTC]",
        )

    else:

        frame["available_at"] = pd.to_datetime(
            frame["available_at"].map(
                lambda value: (
                    pd.NaT
                    if pd.isna(value)
                    else _normalize_timestamp(value)
                )
            ),
            utc=True,
        )

    if "availability_basis" not in frame.columns:

        frame["availability_basis"] = (
            frame["available_at"]
            .notna()
            .map({
                True: "provided",
                False: "unknown",
            })
        )

    frame["availability_basis"] = (
        frame["availability_basis"].astype(object)
    )

    if not frame["instrument_id"].map(
        lambda value: (
            isinstance(value, str)
            and ":" in value
            and bool(value.split(":", 1)[0])
            and bool(value.split(":", 1)[1])
        )
    ).all():
        raise ValueError("Invalid instrument ID.")

    markets = frame["instrument_id"].str.split(
        ":",
        n=1,
    ).str[0]

    delay = pd.Timedelta(seconds=delay_seconds)

    for market in markets.unique():

        if market not in calendar_index:
            raise ValueError(
                f"Missing calendar: {market}"
            )

        config = calendar_index[market]

        mask = markets.eq(market)

        local_dates = (
            frame.loc[mask, "timestamp"]
            .dt.tz_convert(config["timezone"])
            .dt.strftime("%Y-%m-%d")
        )

        closing_times = pd.to_datetime(
            local_dates.map(config["closes"]),
            utc=True,
        )

        if closing_times.isna().any():
            raise ValueError(
                f"Unknown or non-trading date: {market}"
            )

        existing = frame.loc[mask, "available_at"]

        invalid = existing.notna() & (
            existing < closing_times
        )

        if invalid.any():
            raise ValueError(
                "Daily data cannot be available before closing."
            )

        estimated = existing.isna()

        frame.loc[mask, "available_at"] = (
            existing.fillna(closing_times + delay)
        )

        estimated_mask = (
            mask & frame["available_at"].notna()
        )

        estimated_mask.loc[mask] = estimated

        frame.loc[
            estimated_mask,
            "availability_basis",
        ] = "estimated_market_close"

    return frame


# ==================================================
# 模組資訊
# ==================================================

def get_availability_info() -> dict[str, Any]:
    """
    取得資訊可取得時間模型資訊。

    @debug
    """

    return {
        "module": "availability_model",
        "version": MODEL_VERSION,

        "supported_features": [
            "daily_availability_model",
            "multiple_markets",
            "multiple_instruments",
            "calendar_based_availability",
            "publication_delay",
            "availability_traceability",
            "existing_timestamp_preservation",
        ],

        "limitations": [
            "目前僅支援日線行情",
            "推估時間不等於真實公開時間",
            "尚未處理財報及公司行為",
            "尚未處理歷史資料版本修正",
        ],
    }