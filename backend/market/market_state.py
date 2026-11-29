"""
Market State

管理歷史模擬環境中的個別商品市場狀態。

不負責：
    1. 市場資料下載。
    2. 資料庫操作。
    3. 持倉及資金管理。
    4. 分析因子計算。
    5. 交易策略判斷。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pandas as pd

from backend.market.information_guard import InformationGuard


STATE_VERSION = "1.0.0"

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


class MarketState:
    """管理獨立模擬環境的市場狀態。"""

    def __init__(
        self,
        data: pd.DataFrame,
    ) -> None:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Data must be a DataFrame.")

        if data.columns.duplicated().any():
            raise ValueError("Duplicate column names.")

        for column in REQUIRED_COLUMNS:

            if column not in data.columns:
                raise ValueError(
                    f"Missing column: {column}"
                )

        for column in ("instrument_id", "interval"):

            if not data[column].map(
                lambda value: isinstance(value, str)
                and bool(value.strip())
            ).all():
                raise ValueError(
                    f"Invalid values in {column}."
                )

        self._guard = InformationGuard(
            data=data,
            availability_column="available_at",
            event_column="timestamp",
        )

        self._current_time = None

        self._states: dict[
            tuple[str, str], dict
        ] = {}

    @property
    def current_time(self) -> pd.Timestamp | None:
        """取得目前市場狀態的模擬時間。"""

        return self._current_time

    def advance_to(
        self,
        current_time: Any,
    ) -> None:
        """更新至指定模擬時間。"""

        timestamp = pd.Timestamp(current_time)

        if pd.isna(timestamp):
            raise ValueError("Invalid timestamp.")

        if timestamp.tzinfo is None:
            raise ValueError(
                "Timestamp must include timezone."
            )

        timestamp = timestamp.tz_convert("UTC")

        if self._current_time is not None:

            if timestamp < self._current_time:
                raise ValueError(
                    "Market time cannot move backward."
                )

        visible = self._guard.get_newly_visible_data(
            previous_time=self._current_time,
            current_time=timestamp,
        )

        for record in visible.to_dict("records"):

            key = (
                record["instrument_id"],
                record["interval"],
            )

            previous = self._states.get(key)

            if (
                previous is None
                or record["timestamp"]
                >= previous["timestamp"]
            ):

                self._states[key] = record

        self._current_time = timestamp

    def get_instrument_state(
        self,
        instrument_id: str,
        interval: str = "1d",
    ) -> dict | None:
        """取得指定商品最近一筆可見行情。"""

        key = (instrument_id, interval)

        state = self._states.get(key)

        if state is None:
            return None

        return deepcopy(state)

    def list_instruments(self) -> list[str]:
        """列出目前具有可見行情的商品。"""

        return sorted({
            instrument_id
            for instrument_id, _ in self._states
        })

    def get_snapshot(self) -> dict[str, Any]:
        """取得目前市場狀態快照。"""

        return {
            "current_time": (
                self._current_time.isoformat()
                if self._current_time is not None
                else None
            ),

            "instrument_count": len(
                self.list_instruments()
            ),

            "state_count": len(self._states),

            "market_states": deepcopy(
                list(self._states.values())
            ),
        }

    def reset(self) -> None:
        """重置市場狀態。"""

        self._current_time = None
        self._states.clear()


def get_market_state_info() -> dict[str, Any]:
    """
    取得市場狀態管理器資訊。

    @debug
    """

    return {
        "module": "market_state",
        "version": STATE_VERSION,

        "supported_features": [
            "multiple_instruments",
            "multiple_intervals",
            "independent_market_state",
            "incremental_state_update",
            "point_in_time_access",
            "market_snapshot",
            "reset",
        ],

        "limitations": [
            "不管理持倉",
            "不計算分析因子",
            "不判定商品是否可交易",
            "不處理歷史資料版本衝突",
            "依賴有效的資訊可取得時間",
        ],
    }