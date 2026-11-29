"""
Time Engine

負責歷史模擬時間序列及時間狀態管理。

不負責：
    1. 市場資料查詢。
    2. 分析因子計算。
    3. 策略判斷。
    4. 交易執行。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.market.market_calendar import (
    query_calendar,
    get_trading_sessions,
)


TIME_ENGINE_VERSION = "1.0.0"

SUPPORTED_MODES = (
    "daily_close",
    "session_boundary",
)


def _normalize_timestamp(
    value: str | datetime,
) -> datetime:
    """統一將時間轉換為 UTC。"""

    if isinstance(value, str):
        value = datetime.fromisoformat(value)

    if not isinstance(value, datetime):
        raise TypeError("Invalid timestamp type.")

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include timezone.")

    return value.astimezone(timezone.utc)


# ==================================================
# 時間序列生成
# ==================================================

def build_timeline(
    calendars: list[dict],
    start: str,
    end: str,
    mode: str = "daily_close",
) -> list[str]:
    """
    根據一個或多個市場日曆建立模擬時間序列。

    daily_close:
        每個市場每日最後一個交易時段的收盤時間。

    session_boundary:
        每個交易時段的開始及結束時間。

    @debug
    """

    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported mode: {mode}")

    if not isinstance(calendars, list):
        raise TypeError("Calendars must be a list.")

    if not calendars:
        raise ValueError("No calendars provided.")

    timestamps = set()

    for calendar in calendars:

        result = query_calendar(
            calendar=calendar,
            start=start,
            end=end,
        )

        if not result["fully_known"]:
            raise ValueError(
                f"Unknown calendar dates: {calendar['market']}"
            )

        for day in result["trading_dates"]:

            sessions = get_trading_sessions(
                calendar=calendar,
                day=day,
            )

            if mode == "daily_close":

                closing = max(
                    _normalize_timestamp(session["close"])
                    for session in sessions
                )

                timestamps.add(closing)

            else:

                for session in sessions:

                    timestamps.add(
                        _normalize_timestamp(session["open"])
                    )

                    timestamps.add(
                        _normalize_timestamp(session["close"])
                    )

    return [
        timestamp.isoformat()
        for timestamp in sorted(timestamps)
    ]


# ==================================================
# 時間引擎
# ==================================================

class TimeEngine:
    """管理獨立的模擬時間狀態。"""

    def __init__(
        self,
        timeline: list[str | datetime],
    ) -> None:

        self._timeline = tuple(sorted({
            _normalize_timestamp(value)
            for value in timeline
        }))

        self._size = len(self._timeline)
        self._index = -1

    @property
    def timeline(self) -> tuple[datetime, ...]:
        """取得唯讀時間序列。"""

        return self._timeline

    @property
    def current_time(self) -> datetime | None:
        """取得目前模擬時間。"""

        if self._index < 0:
            return None

        return self._timeline[self._index]

    @property
    def index(self) -> int:
        """取得目前時間索引。"""

        return self._index

    @property
    def size(self) -> int:
        """取得時間序列長度。"""

        return self._size

    @property
    def finished(self) -> bool:
        """判定是否已到達時間序列終點。"""

        return self._index + 1 >= self._size

    @property
    def remaining(self) -> int:
        """取得剩餘時間步數。"""

        return self._size - self._index - 1

    def peek(self) -> datetime | None:
        """取得下一個時間點，但不推進時間。"""

        if self.finished:
            return None

        return self._timeline[self._index + 1]

    def advance(self) -> datetime | None:
        """推進至下一個時間點。"""

        if self.finished:
            return None

        self._index += 1

        return self._timeline[self._index]

    def reset(self) -> None:
        """重置模擬時間狀態。"""

        self._index = -1

    def get_state(self) -> dict[str, Any]:
        """取得目前時間引擎狀態。"""

        current = self.current_time

        return {
            "current_time": (
                current.isoformat()
                if current is not None
                else None
            ),
            "index": self._index,
            "total_steps": self._size,
            "completed_steps": self._index + 1,
            "remaining_steps": self.remaining,
            "finished": self.finished,
        }


# ==================================================
# 模組資訊
# ==================================================

def get_time_engine_info() -> dict[str, Any]:
    """
    取得時間引擎資訊。

    @debug
    """

    return {
        "module": "time_engine",
        "version": TIME_ENGINE_VERSION,

        "supported_modes": list(SUPPORTED_MODES),

        "supported_features": [
            "precomputed_timeline",
            "multiple_market_synchronization",
            "constant_time_advancement",
            "independent_simulation_state",
            "immutable_timeline",
            "utc_normalization",
            "custom_timeline",
            "reset",
        ],

        "limitations": [
            "不負責市場資料載入",
            "不負責資訊隔離",
            "不負責事件分派",
            "尚未提供分鐘級時間序列生成器",
        ],
    }