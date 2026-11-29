"""
Factor Interface

定義分析因子的統一介面。

負責：
    1. 因子基本資訊。
    2. 參數處理規範。
    3. 歷史資料需求規範。
    4. 輸入資料驗證。
    5. 輸出結果驗證。

不負責：
    1. 市場資料取得。
    2. 歷史資訊隔離。
    3. 因子註冊及探索。
    4. 運算排程及快取。
    5. 硬體加速。
    6. 策略及圖表繪製。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import pandas as pd


INTERFACE_VERSION = "1.0.0"


class Factor(ABC):
    """分析因子抽象基底類別。"""

    name: str = ""
    version: str = "1.0.0"
    description: str = ""
    required_columns: tuple[str, ...] = ()

    # ==============================================
    # 抽象介面
    # ==============================================

    @abstractmethod
    def normalize_parameters(
        self,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        """
        驗證參數並補充預設值。
        """
        raise NotImplementedError

    @abstractmethod
    def required_history(
        self,
        parameters: dict[str, Any],
    ) -> int | None:
        """
        回傳產生有效結果所需的最低歷史資料筆數。

        int:
            最低歷史資料筆數。

        None:
            需要完整的可見歷史資料。

        最低筆數不代表所有因子都可以截斷歷史
        資料後得到完全相同的運算結果。
        """
        raise NotImplementedError

    @abstractmethod
    def calculate(
        self,
        data: pd.DataFrame,
        parameters: dict[str, Any],
    ) -> pd.Series | pd.DataFrame:
        """
        執行因子運算。

        不得修改輸入資料。
        不得使用未來資訊。
        輸出索引必須與輸入索引一致。
        """
        raise NotImplementedError

    # ==============================================
    # 輸入驗證
    # ==============================================

    def validate_input(
        self,
        data: pd.DataFrame,
    ) -> None:

        if not isinstance(data, pd.DataFrame):
            raise TypeError(
                "Input must be a pandas DataFrame."
            )

        if data.columns.has_duplicates:
            raise ValueError("Duplicate input columns.")

        if data.index.has_duplicates:
            raise ValueError("Duplicate input index.")

        missing_columns = [
            column
            for column in self.required_columns
            if column not in data.columns
        ]

        if missing_columns:
            raise ValueError(
                f"Missing required columns: {missing_columns}"
            )

        # 第一版僅處理單一商品及單一時間週期。

        for column in ("instrument_id", "interval"):

            if column not in data.columns:
                continue

            if data[column].isna().any():
                raise ValueError(
                    f"Missing values in {column}."
                )

            if data[column].nunique() > 1:
                raise ValueError(
                    f"Multiple values in {column}."
                )

        # 確保時間序列按照正確順序排列。

        if "timestamp" in data.columns:

            timestamps = data["timestamp"]

            if timestamps.isna().any():
                raise ValueError("Missing timestamps.")

            if timestamps.duplicated().any():
                raise ValueError("Duplicate timestamps.")

            if not timestamps.is_monotonic_increasing:
                raise ValueError(
                    "Timestamps must be sorted."
                )

    # ==============================================
    # 統一執行入口
    # ==============================================

    def execute(
        self,
        data: pd.DataFrame,
        parameters: dict[str, Any] | None = None,
    ) -> pd.Series | pd.DataFrame:

        if parameters is None:
            parameters = {}

        if not isinstance(parameters, dict):
            raise TypeError(
                "Parameters must be a dictionary."
            )

        normalized = self.normalize_parameters(
            parameters.copy()
        )

        if not isinstance(normalized, dict):
            raise TypeError(
                "Normalized parameters must be a dictionary."
            )

        self.validate_input(data)

        result = self.calculate(
            data,
            normalized,
        )

        # 輸出驗證

        if not isinstance(
            result, (pd.Series, pd.DataFrame)
        ):
            raise TypeError(
                "Factor output must be Series or DataFrame."
            )

        if not result.index.equals(data.index):
            raise ValueError(
                "Output index does not match input index."
            )

        if isinstance(result, pd.DataFrame):
            if result.columns.has_duplicates:
                raise ValueError(
                    "Duplicate output columns."
                )

        return result

    # ==============================================
    # 因子資訊
    # ==============================================

    def get_info(self) -> dict[str, Any]:

        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "required_columns": list(
                self.required_columns
            ),
            "interface_version": INTERFACE_VERSION,
        }


# ==================================================
# 模組資訊
# ==================================================

def get_factor_interface_info() -> dict[str, Any]:
    """
    取得 Factor Interface 模組資訊。

    @debug
    """

    return {
        "module": "factor_interface",
        "version": INTERFACE_VERSION,

        "supported_features": [
            "abstract_factor_interface",
            "custom_factor_inheritance",
            "parameter_normalization",
            "history_requirement",
            "input_validation",
            "output_validation",
            "single_output",
            "multiple_outputs",
            "index_preservation",
        ],

        "limitations": [
            "不管理歷史資訊隔離",
            "不強制保證輸入資料不可變",
            "不負責因子註冊",
            "不負責運算快取",
            "不負責硬體加速",
            "尚未支援跨商品運算",
            "尚未支援非時間序列輸出",
        ],
    }