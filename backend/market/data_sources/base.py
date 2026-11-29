
"""
Backtest_v4 - Data Source Contract

定義行情資料來源的統一介面。
不依賴 GUI、回測引擎或特定資料供應商。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping

import pandas as pd


__version__ = "1.0.0"


@dataclass(frozen=True, slots=True)
class DataSourceRequest:
    """統一行情資料請求。"""

    instrument: str

    start_date: date | None = None
    end_date: date | None = None

    filter_dates: bool = False

    interval: str = "1d"

    options: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self):

        if (
            not isinstance(self.instrument, str)
            or not self.instrument.strip()
        ):
            raise ValueError("股票識別碼不得為空。")

        if not isinstance(self.options, Mapping):
            raise TypeError("options 必須為 Mapping。")

        if type(self.filter_dates) is not bool:
            raise TypeError("filter_dates 必須為布林值。")

        if self.filter_dates:

            if (
                self.start_date is None
                or self.end_date is None
            ):
                raise ValueError("缺少日期篩選範圍。")

            if self.start_date > self.end_date:
                raise ValueError("開始日期不得晚於結束日期。")

        if self.interval != "1d":
            raise ValueError("目前回測僅支援日線資料。")


@dataclass(frozen=True, slots=True)
class DataSourceResult:
    """資料來源的標準輸出。"""

    instrument_id: str

    frame: pd.DataFrame

    audit: dict[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self):

        if (
            not isinstance(self.instrument_id, str)
            or not self.instrument_id.strip()
        ):
            raise ValueError("無效的內部股票識別碼。")

        if not isinstance(self.frame, pd.DataFrame):
            raise TypeError("行情必須為 DataFrame。")

        if self.frame.empty:
            raise ValueError("行情資料不得為空。")

        if not isinstance(self.audit, dict):
            raise TypeError("audit 必須為字典。")


class BaseDataSource(ABC):
    """所有行情資料來源的共同基類。"""

    key: str = ""
    label: str = ""

    @abstractmethod
    def resolve_instrument_id(
        self,
        instrument: str,
    ) -> str:
        """將來源股票代碼轉換為內部識別碼。"""

        raise NotImplementedError

    @abstractmethod
    def load(
        self,
        request: DataSourceRequest,
    ) -> DataSourceResult:
        """載入並適配行情資料。"""

        raise NotImplementedError

    def validate_request(
        self,
        request: DataSourceRequest,
    ) -> None:
        """驗證資料來源特有的請求參數。"""

        if not isinstance(request, DataSourceRequest):
            raise TypeError("無效的行情請求。")

        self.resolve_instrument_id(
            request.instrument
        )

    def is_available(self) -> bool:
        """檢查資料來源是否可使用。"""

        return True

    def get_info(self) -> dict[str, Any]:
        """提供資料來源描述資訊。"""

        return {
            "key": self.key,
            "label": self.label,
            "available": self.is_available(),
        }
