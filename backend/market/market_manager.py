"""
市場資料管理模組（Market Data Manager）。

負責協調市場資料取得、格式轉換、驗證及儲存。

不依賴特定資料供應商，
不直接實作資料下載及資料庫操作。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from time import perf_counter

import pandas as pd

from backend.storage import market_database as database
from backend.market.batch_merger import merge_batches
from backend.market.data_coverage import analyze_coverage
from backend.market.incremental_executor import execute_download_plan
from backend.market.incremental_planner import create_download_plan


MANAGER_VERSION = "1.3.0"


# ==================================================
# 資料供應商註冊表
# ==================================================

_PROVIDERS: dict[str, Callable[..., dict]] = {}
_PROVIDERS_INITIALIZED = False
_PROVIDERS_INITIALIZING = False


def _initialize_providers() -> None:
    """Discover and register providers on the first provider lookup."""

    global _PROVIDERS_INITIALIZED, _PROVIDERS_INITIALIZING

    if _PROVIDERS_INITIALIZED:
        return

    if _PROVIDERS_INITIALIZING:
        raise RuntimeError("Provider initialization is already in progress.")

    _PROVIDERS_INITIALIZING = True

    try:
        # Import lazily so provider discovery cannot introduce an import cycle
        # while this module is being loaded.
        from backend.market.provider_registry import discover_providers

        discovered = discover_providers()

        for name, provider in discovered.items():
            register_provider(name, provider)

        _PROVIDERS_INITIALIZED = True
    finally:
        _PROVIDERS_INITIALIZING = False


def register_provider(
    name: str,
    provider: Callable[..., dict],
) -> None:
    """
    註冊市場資料供應商。

    Args:
        name: 資料供應商名稱。
        provider: 負責取得標準化市場資料集合的函式。

    Raises:
        ValueError: 名稱無效或已經註冊。
        TypeError: 供應商不可呼叫。
    """

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Invalid provider name.")

    name = name.strip().lower()

    if not callable(provider):
        raise TypeError("Provider must be callable.")

    if name in _PROVIDERS:

        if _PROVIDERS[name] is provider:
            return

        raise ValueError(
            f"Provider already registered: {name}"
        )

    _PROVIDERS[name] = provider


def list_providers() -> list[str]:
    """
    列出目前已註冊的資料供應商。

    Returns:
        list[str]: 資料供應商名稱。

    @debug
    """

    _initialize_providers()

    return sorted(_PROVIDERS)


def _get_provider(
    name: str,
) -> Callable[..., dict]:
    """取得已註冊的資料供應商。"""

    _initialize_providers()

    name = name.strip().lower()

    if name not in _PROVIDERS:

        raise ValueError(
            f"Unknown provider: {name}"
        )

    return _PROVIDERS[name]


# ==================================================
# 市場資料取得
# ==================================================

def acquire_market_data(
    source: str,
    arguments: dict,
) -> dict[str, Any]:
    """
    從指定供應商取得標準化市場資料集合。

    Args:
        source: 已註冊的資料供應商名稱。
        arguments: 傳入供應商函式的參數字典。

    Returns:
        dict: 標準化市場資料集合。

    @debug
    """

    if not isinstance(arguments, dict):
        raise TypeError("Arguments must be a dictionary.")

    provider = _get_provider(source)

    bundle = provider(**arguments)

    if not isinstance(bundle, dict):
        raise TypeError("Provider must return a market bundle.")

    required_components = (
        "instrument",
        "market_data",
        "corporate_actions",
        "provenance",
    )

    for component in required_components:

        if component not in bundle:

            raise ValueError(
                f"Missing bundle component: {component}"
            )

    actual_source = bundle["provenance"]["source"]

    if actual_source != source.strip().lower():

        raise ValueError(
            f"Provider source mismatch: {actual_source}"
        )

    return bundle


# ==================================================
# 資料取得及永久儲存
# ==================================================

def collect_market_data(
    source: str,
    arguments: dict,
    filename: str = "Market_v2.db",
    allow_warnings: bool = True,
) -> dict[str, Any]:
    """
    執行完整市場資料取得與儲存流程。

    Args:
        source: 資料供應商名稱。
        arguments: 資料供應商所需要的參數。
        filename: 目標資料庫名稱。
        allow_warnings: 是否接受具有警告的資料。

    Returns:
        dict: 資料取得及儲存結果。

    @debug
    """

    started_at = datetime.now(timezone.utc).isoformat()

    started = perf_counter()

    bundle = acquire_market_data(
        source=source,
        arguments=arguments,
    )

    acquisition_elapsed = perf_counter() - started

    database.create_package(filename)

    saving_started = perf_counter()

    result = database.save_market_bundle(
        bundle=bundle,
        filename=filename,
        allow_warnings=allow_warnings,
    )

    saving_elapsed = perf_counter() - saving_started

    return {
        "status": result["status"],
        "source": source,
        "filename": filename,
        "started_at": started_at,
        "completed_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "elapsed": {
            "acquisition": acquisition_elapsed,
            "saving": saving_elapsed,
            "total": perf_counter() - started,
        },

        "storage_result": result,
    }


# ==================================================
# 市場資料查詢
# ==================================================

def get_market_data(
    instrument_id: str,
    source: str,
    filename: str = "Market_v2.db",
    batch_id: str | None = None,
):
    """
    查詢已儲存的市場行情。

    Args:
        instrument_id: 商品識別碼，例如 TWSE:2330。
        source: 資料供應商名稱。
        filename: 資料庫名稱。
        batch_id: 指定資料版本，省略則使用最新批次。

    Returns:
        pd.DataFrame: 標準化市場行情。

    @debug
    """

    return database.query_market_data(
        instrument_id=instrument_id,
        source=source,
        filename=filename,
        batch_id=batch_id,
    )


def get_merged_market_data(
    instrument_id: str,
    source: str,
    filename: str = "Market_v2.db",
    policy: str = "latest",
) -> dict[str, Any]:
    """
    查詢並整合指定商品的歷史行情批次。

    @debug
    """

    records = database.list_batches(
        filename=filename,
        instrument_id=instrument_id,
        source=source,
    )

    batches = []

    for batch_id in records["batch_id"].tolist():

        batches.append({
            "batch_id": batch_id,
            "market_data": database.query_market_data(
                instrument_id=instrument_id,
                source=source,
                filename=filename,
                batch_id=batch_id,
            ),
            "provenance": database.query_provenance(
                batch_id=batch_id,
                filename=filename,
            ),
        })

    return merge_batches(
        batches=batches,
        policy=policy,
    )


def plan_market_update(
    instrument_id: str,
    source: str,
    start: str,
    end: str,
    filename: str = "Market_v2.db",
    market_timezone: str = "Asia/Taipei",
    expected_dates: list[str] | None = None,
    include_unverified: bool = False,
    max_days: int | None = None,
) -> dict[str, Any]:
    """
    分析現有市場資料並建立增量下載計畫。

    @debug
    """

    records = database.list_batches(
        filename=filename,
        instrument_id=instrument_id,
        source=source,
    )

    if records.empty:
        data = pd.DataFrame(
            columns=[
                "instrument_id",
                "timestamp",
                "interval",
            ]
        )

    else:
        merged = get_merged_market_data(
            instrument_id=instrument_id,
            source=source,
            filename=filename,
        )

        data = merged["market_data"]

        if not data["interval"].eq("1d").all():
            raise ValueError(
                "Update planning currently supports daily data only."
            )

    coverage = analyze_coverage(
        data=data,
        start=start,
        end=end,
        market_timezone=market_timezone,
        expected_dates=expected_dates,
    )

    plan = create_download_plan(
        coverage=coverage,
        include_unverified=include_unverified,
        max_days=max_days,
    )

    return {
        "instrument_id": instrument_id,
        "source": source,
        "filename": filename,
        "interval": "1d",
        "coverage": coverage,
        "download_plan": plan,
    }


def update_market_data(
    source: str,
    arguments: dict,
    filename: str = "Market_v2.db",
    expected_dates: list[str] | None = None,
    include_unverified: bool = False,
    max_days: int | None = None,
    allow_warnings: bool = True,
    continue_on_error: bool = True,
) -> dict[str, Any]:
    """
    執行市場資料增量更新。

    @debug
    """

    if not isinstance(arguments, dict):
        raise TypeError("Arguments must be a dictionary.")

    arguments = arguments.copy()
    source = source.strip().lower()

    required = (
        "symbol",
        "market",
        "market_timezone",
        "start",
        "end",
    )

    for key in required:
        if key not in arguments:
            raise ValueError(f"Missing argument: {key}")

    if arguments.get("interval", "1d") != "1d":
        raise ValueError(
            "Incremental updates currently support daily data only."
        )

    instrument_id = (
        f"{arguments['market']}:{arguments['symbol']}"
    )

    _get_provider(source)

    database.create_package(filename)

    planning = plan_market_update(
        instrument_id=instrument_id,
        source=source,
        start=arguments["start"],
        end=arguments["end"],
        filename=filename,
        market_timezone=arguments["market_timezone"],
        expected_dates=expected_dates,
        include_unverified=include_unverified,
        max_days=max_days,
    )

    def handler(start: str, end: str) -> dict:
        task_arguments = {
            **arguments,
            "start": start,
            "end": end,
        }

        return collect_market_data(
            source=source,
            arguments=task_arguments,
            filename=filename,
            allow_warnings=allow_warnings,
        )

    execution = execute_download_plan(
        plan=planning["download_plan"],
        handler=handler,
        continue_on_error=continue_on_error,
    )

    return {
        "status": execution["status"],
        "instrument_id": instrument_id,
        "source": source,
        "filename": filename,
        "planning": planning,
        "execution": execution,
    }


# ==================================================
# 管理器資訊
# ==================================================

def get_manager_info() -> dict[str, Any]:
    """
    取得市場資料管理器資訊。

    Returns:
        dict: 模組版本、功能及限制。

    @debug
    """

    return {
        "module": "market_manager",
        "version": MANAGER_VERSION,
        "registered_providers": list_providers(),
        "provider_independent": True,

        "supported_features": [
            "provider_registration",
            "market_data_acquisition",
            "market_bundle_storage",
            "market_data_query",
            "cross_batch_query",
            "batch_merge",
            "coverage_analysis",
            "incremental_download_planning",
            "incremental_download_execution",
            "incremental_market_update",
            "partial_failure_handling",
            "execution_time_statistics",
        ],

        "limitations": [
            "尚未實作自動排程",
            "尚未實作歷史時點限制",
            "增量更新目前僅支援日線資料",
            "尚未整合市場交易日曆",
            "下載任務成功不代表資料完整",
        ],
    }
