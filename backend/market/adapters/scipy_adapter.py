"""
SciPy Adapter

提供統計分析與金融數學運算介面。

不負責：
    1. 市場資料取得。
    2. 模擬時間管理。
    3. 策略判斷。
    4. 結果快取。
    5. 圖表繪製。
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Any

import numpy as np


ADAPTER_VERSION = "1.0.0"


# ==================================================
# 延遲載入
# ==================================================

def _load_stats():

    from scipy import stats

    return stats


# ==================================================
# 資料驗證
# ==================================================

def _prepare_array(
    data: Any,
    minimum_size: int = 1,
) -> np.ndarray:

    raw = np.asarray(data)

    if raw.ndim != 1:
        raise ValueError("Input must be one-dimensional.")

    if raw.dtype.kind not in "iuf":
        raise TypeError("Input must contain real numeric values.")

    array = np.ascontiguousarray(
        raw, dtype=np.float64
    )

    if len(array) < minimum_size:
        raise ValueError("Insufficient input data.")

    if not np.isfinite(array).all():
        raise ValueError("Input contains non-finite values.")

    return array


def _prepare_pair(
    x: Any,
    y: Any,
    minimum_size: int = 2,
) -> tuple[np.ndarray, np.ndarray]:

    x = _prepare_array(x, minimum_size)
    y = _prepare_array(y, minimum_size)

    if len(x) != len(y):
        raise ValueError("Input length mismatch.")

    return x, y


# ==================================================
# 線性迴歸
# ==================================================

def linear_regression(
    x: Any,
    y: Any,
) -> dict[str, float]:
    """
    計算線性迴歸。

    @debug
    """

    x, y = _prepare_pair(x, y)

    if np.all(x == x[0]):
        raise ValueError("Independent variable is constant.")

    stats = _load_stats()

    result = stats.linregress(x, y)

    return {
        "slope": float(result.slope),
        "intercept": float(result.intercept),
        "r_value": float(result.rvalue),
        "r_squared": float(result.rvalue ** 2),
        "p_value": float(result.pvalue),
        "standard_error": float(result.stderr),
    }


# ==================================================
# Pearson 相關係數
# ==================================================

def pearson_correlation(
    x: Any,
    y: Any,
) -> dict[str, float]:
    """
    計算 Pearson 線性相關係數。

    @debug
    """

    x, y = _prepare_pair(x, y)

    if np.all(x == x[0]) or np.all(y == y[0]):
        raise ValueError("Constant input.")

    stats = _load_stats()

    result = stats.pearsonr(x, y)

    return {
        "correlation": float(result.statistic),
        "p_value": float(result.pvalue),
    }


# ==================================================
# Spearman 相關係數
# ==================================================

def spearman_correlation(
    x: Any,
    y: Any,
) -> dict[str, float]:
    """
    計算 Spearman 排名相關係數。

    @debug
    """

    x, y = _prepare_pair(
        x, y, minimum_size=3
    )

    if np.all(x == x[0]) or np.all(y == y[0]):
        raise ValueError("Constant input.")

    stats = _load_stats()

    result = stats.spearmanr(x, y)

    return {
        "correlation": float(result.statistic),
        "p_value": float(result.pvalue),
    }


# ==================================================
# Z-Score 標準化
# ==================================================

def z_score(
    data: Any,
    ddof: int = 0,
) -> np.ndarray:
    """
    計算指定資料區間的 Z-Score。

    不得直接以包含未來資料的完整時間序列，
    作為歷史時點的標準化依據。

    @debug
    """

    array = _prepare_array(
        data, minimum_size=2
    )

    if type(ddof) is not int or not 0 <= ddof < len(array):
        raise ValueError("Invalid ddof.")

    if np.all(array == array[0]):
        return np.full(
            array.shape, np.nan
        )

    stats = _load_stats()

    return np.asarray(
        stats.zscore(array, ddof=ddof),
        dtype=np.float64,
    )


# ==================================================
# 百分位排名
# ==================================================

def percentile_rank(
    data: Any,
    score: float,
    kind: str = "rank",
) -> float:
    """
    計算指定數值在樣本中的百分位排名。

    @debug
    """

    array = _prepare_array(data)

    if kind not in (
        "rank",
        "weak",
        "strict",
        "mean",
    ):
        raise ValueError("Invalid percentile rank method.")

    if isinstance(score, (bool, np.bool_)):
        raise TypeError("Invalid score.")

    if not isinstance(
        score, (int, float, np.integer, np.floating)
    ):
        raise TypeError("Score must be numeric.")

    if not np.isfinite(score):
        raise ValueError("Invalid score.")

    stats = _load_stats()

    return float(
        stats.percentileofscore(
            array,
            score,
            kind=kind,
        )
    )


# ==================================================
# 模組資訊
# ==================================================

def get_adapter_info() -> dict[str, Any]:
    """
    取得 SciPy Adapter 資訊。

    @debug
    """

    return {
        "module": "scipy_adapter",
        "version": ADAPTER_VERSION,
        "backend": "scipy",
        "library_version": version("scipy"),

        "supported_features": [
            "lazy_loading",
            "numeric_input_validation",
            "linear_regression",
            "pearson_correlation",
            "spearman_correlation",
            "z_score",
            "percentile_rank",
        ],

        "limitations": [
            "不管理歷史資訊隔離",
            "不負責因子快取",
            "不管理硬體加速",
            "不自動執行滾動視窗運算",
            "不負責時間序列對齊",
            "不直接支援圖形分析",
        ],
    }