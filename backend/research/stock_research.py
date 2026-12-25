
from __future__ import annotations

import re
import numpy as np
import pandas as pd

from backend.research.stock_features import calculate_features
from backend.research.stock_classification import classify_stocks
from backend.computing.computing_engine import ComputingEngine
from backend.computing.computing_profile import ComputingProfile
from backend.computing.computing_profile import ComputingBackend
from backend.computing.computing_profile import ExecutionMode
from backend.computing.backend_registry import BackendRegistry
from backend.market.yfinance_backtest import download_twse_snapshot


def normalize_symbols(text):
    symbols = []

    for token in re.split(r"[,;，；\s]+", text.strip()):
        if not token:
            continue

        token = token.upper()

        if token.isdigit():
            token += ".TW"

        if not re.fullmatch(r"[0-9]{4,6}\.TW", token):
            raise ValueError(f"Invalid TWSE symbol: {token}")

        if token not in symbols:
            symbols.append(token)

    if len(symbols) < 2:
        raise ValueError("至少輸入兩檔不同股票。")

    return symbols


def feature_task(symbol, prices, metadata):
    try:
        features = calculate_features(prices)

        return {
            **metadata,
            **features,
            "symbol": symbol,
            "status": "completed",
            "error": "",
        }

    except Exception as exc:
        return {
            **metadata,
            "symbol": symbol,
            "status": "failed",
            "error": str(exc),
        }


def load_research_prices(symbol, start, end, *, missing_data_policy=None,
                         confirm_missing=None, policy_source="explicit", cache_settings=None):
    from backend.settings.app_settings import AppSettings, validate_market_data_policy
    if missing_data_policy is None:
        missing_data_policy, policy_source = AppSettings().market_policy_context()
    validate_market_data_policy(missing_data_policy)
    from backend.market.provider_cache import cache_options
    options = cache_options(cache_settings) if cache_settings is not None else {}
    snapshot, audit = download_twse_snapshot(
        symbol, start, end, missing_data_policy=missing_data_policy,
        include_adjusted_close=True, confirm_missing=confirm_missing,
        policy_source=policy_source, **options,
    )
    # The current volatility/ER kernel assumes adjacent daily observations.
    # Isolate this symbol rather than compress missing sessions into one day.
    if audit["missing_dates"]:
        raise ValueError(f"Stock features require consecutive sessions; missing={audit['missing_dates']}; audit={audit!r}")
    dates = snapshot["trading_date"].astype(str)
    prices = snapshot["adj_close"].to_numpy(dtype=np.float64)
    if not np.isfinite(prices).all() or np.any(prices <= 0):
        raise ValueError("Invalid adjusted close.")
    metadata = {
        "requested_start": start.isoformat(), "requested_end": end.isoformat(),
        "actual_start": dates.iloc[0], "actual_end": dates.iloc[-1],
        "price_basis": "yfinance_adjusted_close",
        "coverage_ratio": audit.get("coverage_ratio"),
        "downloaded_at": audit.get("downloaded_at"),
        "market_audit": audit,
    }
    return prices, metadata


def run_stock_research(
    symbols, start, end, computing,
    progress=None, phase=None, *, missing_data_policy=None,
    confirm_missing=None, policy_source="explicit", error_policy=None, cache_settings=None,
):
    if start > end:
        raise ValueError("開始日期不得晚於結束日期。")

    from backend.settings.app_settings import AppSettings, validate_market_data_policy
    if missing_data_policy is None or error_policy is None:
        manager = AppSettings()
        effective = manager.effective()
        if missing_data_policy is None:
            missing_data_policy, policy_source = manager.market_policy_context(effective)
        if error_policy is None:
            error_policy = effective["task_queue"]["error_policy"]
    validate_market_data_policy(missing_data_policy)
    registry = BackendRegistry()
    registry.discover()

    if not registry.check_availability("numba"):
        raise RuntimeError("Numba backend unavailable.")

    tasks = []
    failed = []
    total = len(symbols)

    for index, symbol in enumerate(symbols):
        if phase:
            phase(f"下載行情 {index + 1}/{total}: {symbol}")

        try:
            prices, metadata = load_research_prices(
                symbol, start, end, missing_data_policy=missing_data_policy,
                confirm_missing=confirm_missing, policy_source=policy_source, cache_settings=cache_settings,
            )

            if len(prices) < 60:
                raise ValueError(
                    "Less than 60 daily observations."
                )

            tasks.append((symbol, prices, metadata))

        except ValueError as exc:
            if error_policy == "strict":
                raise
            failed.append({
                "symbol": symbol,
                "requested_start": start.isoformat(),
                "requested_end": end.isoformat(),
                "status": "failed",
                "error": str(exc),
                "missing_data_policy": missing_data_policy,
                "policy_source": policy_source,
            })

        if progress:
            progress(index + 1, total * 2)

    if phase:
        phase("正在計算股票特徵……")

    mode = ExecutionMode(computing["execution_mode"])

    profile = ComputingProfile(
        backend=ComputingBackend.NUMBA,
        execution=mode,
        max_workers=(
            1 if mode == ExecutionMode.SEQUENTIAL
            else computing["max_workers"]
        ),
        batch_size=computing.get("batch_size", 8),
    )

    def report_progress(done, count):
        if progress:
            progress(total + len(failed) + done, total * 2)

    if tasks:
        with ComputingEngine(profile, registry=registry) as engine:
            report = engine.execute_tasks(
                feature_task,
                tasks,
                progress_callback=report_progress,
            )

        records = report["results"] + failed
    else:
        records = failed

    by_symbol = {row["symbol"]: row for row in records}
    records = [by_symbol[symbol] for symbol in symbols]

    valid_count = sum(
        row.get("status") == "completed"
        for row in records
    )

    if valid_count >= 2:
        result = classify_stocks(records)
    else:
        for row in records:
            row["group"] = "未分類"

        result = {
            "records": records,
            "volatility_cutoff": None,
            "er_cutoff": None,
            "valid_count": valid_count,
            "failed_count": total - valid_count,
        }

    result["backend"] = "numba"
    result["execution_mode"] = mode.value

    if progress:
        progress(total * 2, total * 2)

    return result
