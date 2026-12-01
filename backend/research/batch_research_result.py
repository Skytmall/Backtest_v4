
"""Persistent batch performance data for research."""

from __future__ import annotations

import csv
import json
import math
import os
import shutil
import tempfile
import uuid

from datetime import datetime
from pathlib import Path

from backend.backtest.backtest_runner import BacktestSummary
from backend.backtest.numerical.numerical_full_result import NumericalFullResult
from backend.backtest.performance_analysis import (
    analyze_equity,
    analyze_advanced,
)


FORMAT_VERSION = "1.1.0"

METRICS = (
    "total_return_pct",
    "max_drawdown_pct",
    "cagr_pct",
    "sharpe",
    "completed_trades",
    "win_rate",
    "average_trade_return_pct",
    "profit_factor",
    "final_equity",
    "annual_trade_count_mean",
    "annual_trade_count_median",
)

FIELDS = (
    "run_id",
    "task_id",
    "instrument",
    "strategy",
    "backend",
    "status",
    "error",
    "parameters",
    "coverage_ratio",
    "missing_dates",
    "position_management",
    *METRICS,
)


def _number(value):
    if value is None:
        return ""

    value = float(value)

    return value if math.isfinite(value) else ""


def result_row(record, run_id, audits):
    audit = audits.get(record.instrument, {})
    settings = record.task.settings

    row = {
        "run_id": run_id,
        "task_id": record.task_id,
        "instrument": record.instrument,
        "strategy": record.strategy_key,
        "backend": settings["backend"],
        "status": "completed" if record.success else "failed",
        "error": "" if record.success else str(record.error),
        "parameters": json.dumps(
            record.parameters,
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        ),
        "coverage_ratio": _number(
            audit.get("coverage_ratio")
        ),
        "missing_dates": json.dumps(
            audit.get("missing_dates", []),
            ensure_ascii=False,
            default=str,
        ),
    }

    from backend.backtest.position_management import effective_controls, normalize_position_management
    from backend.strategies.strategy_registry import get_strategy_definition
    definition = get_strategy_definition(record.strategy_key)
    config = normalize_position_management(settings.get("position_management"))
    controls = effective_controls(definition, config)
    row["position_management"] = json.dumps({"requested": config, "declared_controls": controls,
        "autonomous_hook_required": definition.position_override_sides is not None})
    row.update({key: "" for key in METRICS})

    if not record.success:
        return row

    result = record.result

    if isinstance(
        result, (BacktestSummary, NumericalFullResult)
    ):
        performance = result.performance
        advanced = performance
    else:
        performance = analyze_equity(
            result.equity_curve,
            settings["initial_cash"],
        )
        advanced = analyze_advanced(
            result.equity_curve,
            result.fills,
        )

    cagr = advanced.get("cagr")

    values = {
        "total_return_pct":
            performance.get("total_return_pct"),
        "max_drawdown_pct":
            performance.get("max_drawdown_pct"),
        "cagr_pct":
            None if cagr is None else float(cagr) * 100,
        "sharpe": advanced.get("sharpe"),
        "completed_trades":
            advanced.get("completed_trades"),
        "win_rate":
            advanced.get("win_rate"),
        "average_trade_return_pct":
            advanced.get("average_trade_return_pct"),
        "profit_factor":
            advanced.get("profit_factor"),
        "final_equity":
            performance.get("final_equity"),
        "annual_trade_count_mean": advanced.get("annual_trade_count_mean"),
        "annual_trade_count_median": advanced.get("annual_trade_count_median"),
    }

    row.update({
        key: _number(value)
        for key, value in values.items()
    })

    return row


def save_batch_result(
    directory,
    records,
    *,
    environment,
    computing,
    audits,
    source_environment=None,
    market_frames=None,
):
    from backend.research.batch_duckdb import write_database
    records = list(records)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    run_id = (
        datetime.now().strftime("%Y%m%d_%H%M%S")
        + "_" + uuid.uuid4().hex[:12]
    )

    destination = directory / ("batch_" + run_id)

    staging = Path(tempfile.mkdtemp(
        prefix=".batch-",
        dir=directory,
    ))

    total = 0
    successful = 0

    try:
        with (staging / "results.csv").open(
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=FIELDS,
            )
            writer.writeheader()

            for record in records:
                writer.writerow(
                    result_row(record, run_id, audits)
                )
                total += 1
                successful += int(record.success)

            stream.flush()
            os.fsync(stream.fileno())

        if total == 0:
            raise ValueError("沒有可儲存的回測任務。")

        metadata = {
            "format_version": FORMAT_VERSION,
            "run_id": run_id,
            "created_at":
                datetime.now().astimezone().isoformat(),
            "source_environment": (
                str(source_environment)
                if source_environment else None
            ),
            "environment": environment,
            "computing": computing,
            "audits": audits,
            "task_count": total,
            "success_count": successful,
            "failed_count": total - successful,
            "metrics": list(METRICS),
            "position_management": environment.get("position_management"),
            "benchmark_method": "per_instrument_buy_and_hold_first_open_mark_close",
            "indicator_series_schema": 1,
            "indicator_task_count": sum(bool(getattr(r.result, "indicator_data", None))
                                        for r in records if r.success),
        }

        with (staging / "metadata.json").open(
            "w", encoding="utf-8"
        ) as stream:
            json.dump(
                metadata,
                stream,
                ensure_ascii=False,
                indent=2,
                default=str,
                allow_nan=False,
            )
            stream.flush()
            os.fsync(stream.fileno())

        write_database(staging / "results.duckdb", staging / "results.csv",
                       metadata, records, METRICS, market_frames)
        os.replace(staging, destination)

    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return {
        "directory": destination,
        "csv": destination / "results.csv",
        "duckdb": destination / "results.duckdb",
        "total": total,
        "success": successful,
        "failed": total - successful,
    }
