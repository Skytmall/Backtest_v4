"""
Historical Data Window

提供指定模擬時間下的歷史行情查詢。

不負責：
    1. 市場資料下載。
    2. 資料庫操作。
    3. 分析因子計算。
    4. 交易策略判斷。
"""

from __future__ import annotations

from typing import Any

import pandas as pd


WINDOW_VERSION = "1.0.0"

REQUIRED_COLUMNS = (
    "instrument_id",
    "timestamp",
    "available_at",
    "interval",
    "open",
    "high",
    "low",
    "close",
    "volume",
)


def _normalize_timestamp(value: Any) -> pd.Timestamp:
    """將時間轉換為 UTC。"""

    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError("Invalid timestamp.")

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must include timezone.")

    return timestamp.tz_convert("UTC")


class HistoricalWindow:
    """管理具有資訊時間限制的歷史行情索引。"""

    def __init__(self, data: pd.DataFrame) -> None:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Data must be a DataFrame.")

        if data.columns.duplicated().any():
            raise ValueError("Duplicate column names.")

        for column in REQUIRED_COLUMNS:

            if column not in data.columns:
                raise ValueError(
                    f"Missing column: {column}"
                )

        frame = data.copy(deep=True).reset_index(drop=True)

        for column in ("instrument_id", "interval"):

            if not frame[column].map(
                lambda value: isinstance(value, str)
                and bool(value.strip())
            ).all():
                raise ValueError(
                    f"Invalid values in {column}."
                )

        frame["timestamp"] = pd.to_datetime(
            frame["timestamp"].map(_normalize_timestamp),
            utc=True,
        )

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

        if frame.duplicated(
            subset=[
                "instrument_id",
                "interval",
                "timestamp",
            ]
        ).any():
            raise ValueError("Duplicate market records.")

        self._empty = frame.iloc[:0].copy()

        # 不接受可取得時間未知的行情
        frame = frame.loc[
            frame["available_at"].notna()
        ].copy()

        self._groups = {}

        for key, group in frame.groupby(
            ["instrument_id", "interval"],
            sort=False,
        ):

            group = group.sort_values(
                "timestamp"
            ).reset_index(drop=True)

            visible_at = group["available_at"].where(
                group["available_at"] >= group["timestamp"],
                group["timestamp"],
            )

            visibility_index = pd.DatetimeIndex(
                visible_at
            )

            self._groups[key] = {
                "data": group,

                "timestamps": pd.DatetimeIndex(
                    group["timestamp"]
                ),

                "visible_at": visibility_index,

                "monotonic_visibility": (
                    visibility_index.is_monotonic_increasing
                ),
            }

    # ==============================================
    # 歷史行情查詢
    # ==============================================

    def get_history(
        self,
        instrument_id: str,
        current_time: Any,
        count: int,
        interval: str = "1d",
    ) -> pd.DataFrame:
        """
        取得目前模擬時間最近 N 筆可見行情。

        若資料不足，回傳實際可取得的筆數。
        """

        if type(count) is not int or count <= 0:
            raise ValueError(
                "Count must be a positive integer."
            )

        if current_time is None:
            return self._empty.copy()

        current = _normalize_timestamp(current_time)

        key = (instrument_id, interval)

        group = self._groups.get(key)

        if group is None:
            return self._empty.copy()

        # 快速路徑：資訊發布順序與行情順序一致
        if group["monotonic_visibility"]:

            right = int(
                group["visible_at"].searchsorted(
                    current,
                    side="right",
                )
            )

            left = max(0, right - count)

            return group["data"].iloc[
                left:right
            ].copy()

        # 一般路徑：處理延遲發布及不規則資訊順序
        right = int(
            group["timestamps"].searchsorted(
                current,
                side="right",
            )
        )

        visible = (
            group["visible_at"][:right] <= current
        )

        return (
            group["data"].iloc[:right]
            .loc[visible]
            .tail(count)
            .copy()
        )


def get_window_info() -> dict[str, Any]:
    """
    取得歷史行情視窗資訊。

    @debug
    """

    return {
        "module": "historical_window",
        "version": WINDOW_VERSION,

        "supported_features": [
            "historical_window_query",
            "multiple_instruments",
            "multiple_intervals",
            "precomputed_index",
            "binary_search",
            "future_information_blocking",
            "unknown_availability_blocking",
            "irregular_publication_order",
        ],

        "limitations": [
            "不計算分析因子",
            "不填補缺漏行情",
            "不處理歷史資料版本衝突",
        ],
    }