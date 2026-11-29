"""
TA-Lib Adapter

提供統一的 TA-Lib 技術指標查詢及運算介面。

不負責：
    1. 市場資料取得。
    2. 模擬時間管理。
    3. 因子快取。
    4. 交易策略判斷。
    5. 硬體加速管理。
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Any

import numpy as np
import pandas as pd


ADAPTER_VERSION = "1.0.0"


# ==================================================
# 外部函式庫載入
# ==================================================

def _load_talib():

    import talib
    from talib import abstract

    return talib, abstract


def _create_function(
    name: str,
    parameters: dict[str, Any] | None = None,
):

    talib, abstract = _load_talib()

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Invalid indicator name.")

    name = name.strip().upper()

    if name not in talib.get_functions():
        raise ValueError(f"Unknown indicator: {name}")

    function = abstract.Function(name)

    if parameters is not None:

        if not isinstance(parameters, dict):
            raise TypeError(
                "Parameters must be a dictionary."
            )

        unknown = (
            set(parameters) - set(function.parameters)
        )

        if unknown:
            raise ValueError(
                f"Unknown parameters: {sorted(unknown)}"
            )

        function.set_parameters(parameters.copy())

    return function


# ==================================================
# 技術指標探索
# ==================================================

def list_indicators() -> list[str]:
    """
    列出 TA-Lib 支援的技術指標。

    @debug
    """

    talib, _ = _load_talib()

    return sorted(talib.get_functions())


def list_indicator_groups() -> dict[str, list[str]]:
    """
    列出技術指標分類。

    @debug
    """

    talib, _ = _load_talib()

    return {
        name: sorted(indicators)
        for name, indicators
        in talib.get_function_groups().items()
    }


# ==================================================
# 技術指標資訊
# ==================================================

def _get_required_columns(function) -> list[str]:

    columns = []

    for value in function.input_names.values():

        if isinstance(value, str):
            columns.append(value)

        else:
            columns.extend(value)

    return list(dict.fromkeys(columns))


def get_indicator_info(
    name: str,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    查詢指定技術指標的資訊。

    @debug
    """

    function = _create_function(
        name, parameters
    )

    lookback = int(function.lookback)

    if lookback < 0:
        raise ValueError(
            "Invalid indicator parameters."
        )

    return {
        "name": name.strip().upper(),
        "backend": "talib",
        "library_version": version("TA-Lib"),
        "group": function.info.get("group"),
        "description": function.info.get(
            "display_name"
        ),
        "parameters": dict(function.parameters),
        "input_names": dict(function.input_names),
        "required_columns": _get_required_columns(
            function
        ),
        "output_names": list(function.output_names),
        "lookback": lookback,
        "minimum_history": lookback + 1,
    }


# ==================================================
# 輸入資料驗證
# ==================================================

def _prepare_inputs(
    data: pd.DataFrame,
    required_columns: list[str],
) -> dict[str, np.ndarray]:

    if not isinstance(data, pd.DataFrame):
        raise TypeError(
            "Indicator input must be a DataFrame."
        )

    if data.columns.duplicated().any():
        raise ValueError("Duplicate columns.")

    if not data.index.is_unique:
        raise ValueError("Duplicate index.")

    for column in ("instrument_id", "interval"):

        if column in data.columns:

            if (
                data[column].isna().any()
                or data[column].nunique() > 1
            ):
                raise ValueError(
                    f"Invalid values in {column}."
                )

    if "timestamp" in data.columns:

        timestamps = data["timestamp"]

        if (
            timestamps.isna().any()
            or timestamps.duplicated().any()
            or not timestamps.is_monotonic_increasing
        ):
            raise ValueError(
                "Market data must be time-ordered."
            )

    inputs = {}

    for column in required_columns:

        if column not in data.columns:

            raise ValueError(
                f"Missing input column: {column}"
            )

        if (
            not pd.api.types.is_numeric_dtype(
                data[column]
            )
            or pd.api.types.is_bool_dtype(
                data[column]
            )
            or pd.api.types.is_complex_dtype(
                data[column]
            )
        ):
            raise TypeError(
                f"Invalid numeric column: {column}"
            )

        values = np.ascontiguousarray(
            data[column].to_numpy(
                dtype=np.float64,
                na_value=np.nan,
            )
        )

        if not np.isfinite(values).all():
            raise ValueError(
                f"Non-finite input values: {column}"
            )

        inputs[column] = values

    return inputs


# ==================================================
# 技術指標運算
# ==================================================

def calculate_indicator(
    name: str,
    data: pd.DataFrame,
    parameters: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """
    使用 TA-Lib 計算指定技術指標。

    支援單輸出及多輸出指標。
    保留原始資料索引。
    初始資料不足時回傳 NaN。
    """

    function = _create_function(
        name, parameters
    )

    required_columns = _get_required_columns(
        function
    )

    inputs = _prepare_inputs(
        data, required_columns
    )

    output_names = list(
        function.output_names
    )

    lookback = int(function.lookback)

    if lookback < 0:
        raise ValueError(
            "Invalid indicator parameters."
        )

    if len(data) <= lookback:

        return pd.DataFrame(
            np.nan,
            index=data.index,
            columns=output_names,
        )

    # 呼叫 TA-Lib 底層運算

    result = function(inputs)

    if len(output_names) == 1:

        arrays = [result]

    else:

        arrays = list(result)

    if len(arrays) != len(output_names):

        raise ValueError(
            "Indicator output count mismatch."
        )

    outputs = {}

    for column, values in zip(
        output_names, arrays
    ):

        array = np.asarray(
            values,
            dtype=np.float64,
        ).copy()

        if (
            array.ndim != 1
            or len(array) != len(data)
        ):
            raise ValueError(
                f"Invalid output shape: {column}"
            )

        # 統一初始資料不足的表示方式
        array[:lookback] = np.nan

        outputs[column] = array

    return pd.DataFrame(
        outputs,
        index=data.index,
    )


# ==================================================
# 模組資訊
# ==================================================

def get_adapter_info() -> dict[str, Any]:
    """
    取得 TA-Lib Adapter 資訊。

    @debug
    """

    return {
        "module": "talib_adapter",
        "version": ADAPTER_VERSION,
        "backend": "talib",
        "library_version": version("TA-Lib"),

        "supported_features": [
            "lazy_loading",
            "indicator_discovery",
            "indicator_group_discovery",
            "indicator_metadata",
            "parameter_validation",
            "required_column_detection",
            "lookback_detection",
            "numpy_calculation",
            "single_output",
            "multiple_outputs",
            "index_preservation",
        ],

        "limitations": [
            "不負責資訊可取得時間管理",
            "不負責因子運算快取",
            "不直接支援跨商品運算",
            "不直接支援 GPU 運算",
            "不接受缺失或無限大的輸入值",
            "尚未支援自訂輸入欄位映射",
            "lookback 不代表遞迴指標的完整歷史需求",
        ],
    }