"""
Factor Engine

負責：
    1. 統一因子運算入口。
    2. 因子按需載入。
    3. 因子參數管理。
    4. 歷史資料需求管理。
    5. 可見歷史資料取得。
    6. 因子運算結果整合。

不負責：
    1. 具體數學演算法。
    2. 市場資料下載。
    3. 資料庫管理。
    4. 運算結果快取。
    5. 硬體加速。
    6. 策略與交易決策。
"""

from __future__ import annotations

import sys
import hashlib
import inspect
import pickle

from typing import Any

import pandas as pd

from backend.factors.factor_registry import FactorRegistry
from backend.factors.factor_cache import FactorCache


ENGINE_VERSION = "1.2.0"


# ==================================================
# Factor Engine
# ==================================================

class FactorEngine:

    def __init__(
        self,
        registry: FactorRegistry,
        environment: Any,
        cache: FactorCache | None = None,
    ):

        if not isinstance(registry, FactorRegistry):
            raise TypeError("Invalid factor registry.")

        if not callable(
            getattr(environment, "get_history", None)
        ):
            raise TypeError(
                "Environment must provide get_history()."
            )

        if cache is not None and not isinstance(cache, FactorCache):
            raise TypeError("Invalid factor cache.")

        self._registry = registry
        self._environment = environment
        self._cache = cache

    @staticmethod
    def _build_cache_key(
        metadata: dict[str, Any],
        parameters: dict[str, Any],
        data: pd.DataFrame,
    ) -> tuple[str, str]:

        payload = pickle.dumps(
            (
                ENGINE_VERSION,
                metadata,
                parameters,
                data,
            ),
            protocol=pickle.HIGHEST_PROTOCOL,
        )

        digest = hashlib.sha256(payload).hexdigest()

        return ("factor_result", digest)

    def clear_cache(self) -> None:

        if self._cache is not None:
            self._cache.clear()

    def get_cache_statistics(self) -> dict[str, Any]:

        if self._cache is None:
            return {"enabled": False}

        return {
            "enabled": True,
            **self._cache.get_statistics(),
        }

    # ==============================================
    # 歷史資料需求驗證
    # ==============================================

    @staticmethod
    def _validate_history_count(
        count: int | None,
    ) -> None:

        if count is None:
            return

        if type(count) is not int or count <= 0:
            raise ValueError(
                "History count must be a positive integer."
            )

        if count > sys.maxsize:
            raise ValueError("History count is too large.")

    # ==============================================
    # 歷史資料取得
    # ==============================================

    def _get_history(
        self,
        instrument_id: str,
        interval: str,
        count: int | None,
        completed_only: bool,
    ) -> pd.DataFrame:

        requested_count = (
            sys.maxsize
            if count is None
            else count
        )

        get_history = self._environment.get_history
        kwargs = {
            "instrument_id": instrument_id,
            "count": requested_count,
            "interval": interval,
        }
        try:
            signature = inspect.signature(get_history)
        except (TypeError, ValueError):
            signature = None
        if signature is not None:
            try:
                signature.bind(**kwargs, completed_only=completed_only)
            except TypeError:
                if not completed_only:
                    raise ValueError(
                        "Environment does not support partial history."
                    )
            else:
                kwargs["completed_only"] = completed_only
        elif not completed_only:
            raise ValueError("Environment does not support partial history.")

        data = get_history(**kwargs)

        if not isinstance(data, pd.DataFrame):
            raise TypeError(
                "Environment must return a DataFrame."
            )

        if len(data) > requested_count:
            raise ValueError(
                "Environment returned excessive history."
            )

        return data

    @staticmethod
    def _history_quality(data: pd.DataFrame) -> tuple[str, Any]:
        """Interpret calendar-based diagnostics supplied by the environment."""
        diagnostics = data.attrs.get("timeframe_diagnostics")
        if "status" in data.columns:
            statuses = data["status"]
            if statuses.eq("incomplete").any():
                return "missing", diagnostics
            if statuses.isna().any() or not statuses.isin(
                ["completed", "partial", "incomplete", "unknown"]
            ).all() or statuses.eq("unknown").any():
                return "unknown", diagnostics
        if "missing_count" in data.columns:
            missing = pd.to_numeric(data["missing_count"], errors="coerce")
            if missing.isna().any() or (missing < 0).any():
                return "unknown", diagnostics
            if (missing > 0).any():
                return "missing", diagnostics
        if diagnostics is None:
            return "unknown", None
        original_diagnostics = diagnostics
        unknown_dates = None
        if isinstance(diagnostics, dict) and isinstance(diagnostics.get("periods"), list):
            unknown_dates = diagnostics.get("unknown_dates")
            if not isinstance(unknown_dates, list):
                return "unknown", original_diagnostics
            diagnostics = pd.DataFrame(diagnostics["periods"])
        if not isinstance(diagnostics, pd.DataFrame) or "status" not in diagnostics:
            return "unknown", original_diagnostics
        # Exclude calendar periods before the history passed to the factor.
        if not data.empty and not diagnostics.empty:
            if "period_start" not in diagnostics:
                return "unknown", original_diagnostics
            try:
                if "period_start" in data:
                    first = pd.Timestamp(data["period_start"].iloc[0])
                    starts = pd.to_datetime(data["period_start"], utc=True, errors="raise")
                    start = starts.min()
                    if starts.isna().any():
                        return "unknown", original_diagnostics
                else:
                    first = pd.Timestamp(data.attrs["timeframe_history_period_start"])
                    start = pd.to_datetime(first, utc=True, errors="raise")
                diagnostic_starts = pd.to_datetime(
                    diagnostics["period_start"], utc=True, errors="raise"
                )
            except (KeyError, TypeError, ValueError, OverflowError):
                return "unknown", original_diagnostics
            if pd.isna(start) or diagnostic_starts.isna().any() or not diagnostic_starts.eq(start).any():
                return "unknown", original_diagnostics
            diagnostics = diagnostics.loc[diagnostic_starts >= start]
            if unknown_dates:
                try:
                    unknown = pd.to_datetime(unknown_dates, utc=True, errors="raise")
                except (TypeError, ValueError, OverflowError):
                    return "unknown", original_diagnostics
                if unknown.isna().any():
                    return "unknown", original_diagnostics
                # Intraday starts are instants; calendar unknown_dates are
                # local dates and the diagnostic envelope has no timezone.
                threshold = start.normalize()
                if first.tzinfo is not None:
                    threshold -= pd.Timedelta(days=1)
                if (unknown >= threshold).any():
                    return "unknown", original_diagnostics
        elif unknown_dates:
            return "unknown", original_diagnostics
        if diagnostics.empty and not data.empty:
            return "unknown", original_diagnostics
        statuses = diagnostics["status"]
        if statuses.isna().any() or not statuses.isin(
            ["completed", "partial", "incomplete", "unknown"]
        ).all():
            return "unknown", original_diagnostics
        if statuses.eq("incomplete").any():
            return "missing", original_diagnostics
        if statuses.eq("partial").any() and "missing_count" not in diagnostics:
            return "unknown", original_diagnostics
        if "missing_count" in diagnostics:
            missing = pd.to_numeric(diagnostics["missing_count"], errors="coerce")
            if missing.isna().any() or (missing < 0).any():
                return "unknown", original_diagnostics
            if (missing > 0).any():
                return "missing", original_diagnostics
        if statuses.eq("unknown").any():
            return "unknown", original_diagnostics
        return "complete", original_diagnostics

    # ==============================================
    # 統一運算入口
    # ==============================================

    def calculate(
        self,
        name: str,
        instrument_id: str,
        parameters: dict[str, Any] | None = None,
        version: str | None = None,
        interval: str = "1d",
        history_count: int | None = None,
        use_cache: bool = False,
        completed_only: bool = True,
    ) -> dict[str, Any]:

        # 基礎參數驗證

        for field, value in (
            ("name", name),
            ("instrument_id", instrument_id),
            ("interval", interval),
        ):

            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid {field}.")

        if parameters is None:
            parameters = {}

        if not isinstance(parameters, dict):
            raise TypeError(
                "Parameters must be a dictionary."
            )

        if type(use_cache) is not bool:
            raise TypeError("use_cache must be a boolean.")

        if type(completed_only) is not bool:
            raise TypeError("completed_only must be a boolean.")

        self._validate_history_count(history_count)

        # 按需建立因子

        factor = self._registry.create_factor(
            name,
            version,
        )

        # 取得正規化參數

        normalized = factor.normalize_parameters(
            parameters.copy()
        )

        if not isinstance(normalized, dict):
            raise TypeError(
                "Normalized parameters must be a dictionary."
            )

        # 取得歷史資料需求

        required = factor.required_history(
            normalized
        )

        self._validate_history_count(required)

        if required is None and history_count is not None:
            raise ValueError(
                "Factor requires full visible history."
            )

        if (
            required is not None
            and history_count is not None
            and history_count < required
        ):
            raise ValueError(
                "Requested history is below factor requirement."
            )

        # 取得市場環境允許使用的歷史資料

        data = self._get_history(
            instrument_id=instrument_id,
            interval=interval,
            count=history_count,
            completed_only=completed_only,
        )

        quality, diagnostics = self._history_quality(data)

        # 統一結果資訊

        metadata = {
            "factor": factor.name,
            "version": factor.version,
            "instrument_id": instrument_id,
            "interval": interval,
            "parameters": normalized,
            "required_history": required,
            "requested_history": history_count,
            "available_history": len(data),
            "completed_only": completed_only,
            "data_quality": quality,
            "timeframe_diagnostics": diagnostics,
            "cache_hit": False,
        }

        if quality == "missing" or (
            quality == "unknown" and (
                "timeframe_diagnostics" in data.attrs or "status" in data.columns
                or "missing_count" in data.columns
            )
        ):
            return {
                "status": "data_quality_" + quality,
                **metadata,
                "result": None,
            }

        if completed_only and "status" in data.columns and (
            data["status"].isna().any()
            or not data["status"].eq("completed").all()
        ):
            return {
                "status": "data_quality_unknown",
                **metadata,
                "data_quality": "unknown",
                "result": None,
            }

        # 歷史資料不足

        if data.empty or (
            required is not None
            and len(data) < required
        ):

            return {
                "status": "insufficient_history",
                **metadata,
                "result": None,
            }

        # 確認資料身分

        for column, expected in (
            ("instrument_id", instrument_id),
            ("interval", interval),
        ):

            if column not in data.columns:
                raise ValueError(
                    f"Missing history column: {column}"
                )

            if (
                data[column].isna().any()
                or not data[column].eq(expected).all()
            ):
                raise ValueError(
                    f"Unexpected history identity: {column}"
                )

        cache_key = None

        if use_cache and self._cache is not None:

            try:
                cache_key = self._build_cache_key(
                    metadata,
                    parameters,
                    data,
                )
            except (
                pickle.PicklingError,
                TypeError,
                AttributeError,
                ValueError,
            ):
                cache_key = None

            if cache_key is not None:

                cached = self._cache.get(cache_key)

                if cached is not None:
                    return {
                        "status": "completed",
                        **metadata,
                        "cache_hit": True,
                        "result": cached,
                    }

        # 執行因子
        # 由 Factor Interface 負責輸入及輸出驗證

        result = factor.execute(
            data,
            parameters.copy(),
        )

        if cache_key is not None:
            self._cache.put(cache_key, result)

        return {
            "status": "completed",
            **metadata,
            "result": result,
        }

    # ==============================================
    # 註冊因子資訊
    # ==============================================

    def list_factors(self) -> list[dict[str, Any]]:

        return self._registry.list_factors()

    def get_factor_info(
        self,
        name: str,
        version: str | None = None,
    ) -> dict[str, Any]:

        return self._registry.get_factor_info(
            name,
            version,
        )


# ==================================================
# 模組資訊
# ==================================================

def get_factor_engine_info() -> dict[str, Any]:
    """
    取得 Factor Engine 模組資訊。

    @debug
    """

    return {
        "module": "factor_engine",
        "version": ENGINE_VERSION,

        "supported_features": [
            "unified_calculation",
            "lazy_factor_loading",
            "parameter_normalization",
            "history_requirement",
            "visible_history_access",
            "full_history_support",
            "insufficient_history_handling",
            "factor_version_tracking",
            "single_output",
            "multiple_outputs",
            "optional_result_cache",
            "content_based_cache_key",
            "cache_statistics",
            "cache_invalidation",
            "completed_only_history",
            "history_quality_diagnostics",
        ],

        "limitations": [
            "\u5feb\u53d6\u50c5\u9069\u7528\u65bc\u78ba\u5b9a\u6027\u4e14\u7121\u526f\u4f5c\u7528\u7684\u56e0\u5b50",
            "\u5feb\u53d6\u9375\u751f\u6210\u9700\u8981\u5e8f\u5217\u5316\u8f38\u5165\u8cc7\u6599",
            "\u5feb\u53d6\u4e0d\u652f\u63f4\u8de8\u7a0b\u5e8f\u6301\u4e45\u5316",
            "\u5c1a\u672a\u652f\u63f4\u591a\u57f7\u884c\u7dd2\u5b89\u5168",
        ],
        "legacy_limitations": [
            "尚未支援增量運算",
            "尚未支援平行運算",
            "尚未支援硬體加速",
            "尚未支援因子相依關係",
            "尚未支援跨商品分析",
            "歷史資訊隔離依賴市場環境",
        ],
    }
