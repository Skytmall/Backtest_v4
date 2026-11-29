"""
Information Guard

負責歷史市場資訊隔離，避免未來資訊洩漏。

不負責：
    1. 市場資料下載。
    2. 模擬時間推進。
    3. 推定未知資訊的可取得時間。
    4. 分析因子及交易策略計算。
"""

from __future__ import annotations

from typing import Any

import pandas as pd


GUARD_VERSION = "1.1.0"


# ==================================================
# 時間格式處理
# ==================================================

def _normalize_timestamp(
    value: Any,
) -> pd.Timestamp:
    """將有效時間轉換為 UTC。"""

    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError("Invalid timestamp.")

    if timestamp.tzinfo is None:
        raise ValueError(
            "Timestamp must include timezone."
        )

    return timestamp.tz_convert("UTC")


def _normalize_series(
    values: pd.Series,
) -> pd.Series:
    """標準化時間序列，保留未知時間。"""

    if isinstance(values.dtype, pd.DatetimeTZDtype):
        return values.dt.tz_convert("UTC")

    normalized = [
        pd.NaT if pd.isna(value)
        else _normalize_timestamp(value)
        for value in values
    ]

    return pd.Series(
        pd.to_datetime(normalized, utc=True),
        index=values.index,
    )


# ==================================================
# 預先建立資訊索引
# ==================================================

class InformationGuard:
    """
    管理已載入記憶體的市場資訊。

    初始化時建立時間索引，
    後續查詢不再重新排序全部資料。
    """

    def __init__(
        self,
        data: pd.DataFrame,
        availability_column: str = "available_at",
        event_column: str | None = None,
    ) -> None:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Data must be a DataFrame.")

        if data.columns.duplicated().any():
            raise ValueError("Duplicate column names.")

        if availability_column not in data.columns:
            raise ValueError(
                f"Missing column: {availability_column}"
            )

        frame = data.copy(deep=True)

        availability = _normalize_series(
            frame[availability_column]
        )

        frame[availability_column] = availability

        visible_at = availability.copy()

        if event_column is not None:

            if event_column not in frame.columns:
                raise ValueError(
                    f"Missing column: {event_column}"
                )

            event_time = _normalize_series(
                frame[event_column]
            )

            if event_time.isna().any():
                raise ValueError("Unknown event timestamp.")

            frame[event_column] = event_time

            visible_at = availability.where(
                availability.isna()
                | (availability >= event_time),
                event_time,
            )

        known = visible_at.notna()

        self._total_rows = len(frame)

        self._unknown_rows = int(
            (~known).sum()
        )

        self._data = frame.loc[known].copy()

        self._visible_at = pd.DatetimeIndex(
            visible_at.loc[known]
        )

        order = self._visible_at.argsort(
            kind="stable"
        )

        self._visible_at = self._visible_at.take(order)

        self._data = (
            self._data.iloc[order]
            .reset_index(drop=True)
        )

    def _find_boundary(
        self,
        current_time: Any,
    ) -> int:
        """使用二分搜尋取得資訊可見範圍。"""

        current_time = _normalize_timestamp(
            current_time
        )

        return int(
            self._visible_at.searchsorted(
                current_time,
                side="right",
            )
        )

    def get_visible_data(
        self,
        current_time: Any,
    ) -> pd.DataFrame:
        """取得目前模擬時間已可見的資訊。"""

        boundary = self._find_boundary(
            current_time
        )

        return self._data.iloc[:boundary].copy()

    def get_newly_visible_data(
        self,
        previous_time: Any,
        current_time: Any,
    ) -> pd.DataFrame:
        """取得兩個模擬時間之間新增的可見資訊。"""

        current = _normalize_timestamp(current_time)

        if previous_time is None:
            left = 0
        else:
            previous = _normalize_timestamp(previous_time)

            if previous > current:
                raise ValueError("Invalid visibility range.")

            left = self._find_boundary(previous)

        right = self._find_boundary(current)

        return self._data.iloc[left:right].copy()

    def get_statistics(
        self,
        current_time: Any,
    ) -> dict[str, Any]:
        """取得資訊隔離統計結果。"""

        visible_rows = self._find_boundary(
            current_time
        )

        future_rows = (
            len(self._data) - visible_rows
        )

        return {
            "current_time": (
                _normalize_timestamp(current_time)
                .isoformat()
            ),

            "total_rows": self._total_rows,
            "visible_rows": visible_rows,
            "future_rows": future_rows,
            "unknown_rows": self._unknown_rows,

            "blocked_rows": (
                future_rows + self._unknown_rows
            ),
        }


# ==================================================
# 單次資訊篩選
# ==================================================

def filter_available_data(
    data: pd.DataFrame,
    current_time: str,
    availability_column: str = "available_at",
    event_column: str | None = None,
) -> dict[str, Any]:
    """
    篩選指定時間已可取得的市場資訊。

    適用於單次資料分析及功能測試。
    重複查詢應直接使用 InformationGuard 類別。

    @debug
    """

    guard = InformationGuard(
        data=data,
        availability_column=availability_column,
        event_column=event_column,
    )

    return {
        "market_data": guard.get_visible_data(
            current_time
        ),

        "statistics": guard.get_statistics(
            current_time
        ),
    }


# ==================================================
# 模組資訊
# ==================================================

def get_guard_info() -> dict[str, Any]:
    """
    取得資訊隔離器資訊。

    @debug
    """

    return {
        "module": "information_guard",
        "version": GUARD_VERSION,

        "supported_features": [
            "point_in_time_filtering",
            "future_information_blocking",
            "unknown_availability_blocking",
            "utc_normalization",
            "precomputed_information_index",
            "binary_search",
            "incremental_visibility_query",
            "multiple_instruments",
            "independent_guard_instances",
        ],

        "limitations": [
            "不推定資訊可取得時間",
            "不驗證資料來源提供的時間是否真實",
            "不處理歷史資料版本選擇",
            "不負責分析因子的資訊隔離",
            "不具備完整的存取權限控制",
        ],
    }
