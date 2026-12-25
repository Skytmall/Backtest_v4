
"""Backtest_v4 desktop backtest page.

Version: 1.0.0
Uses the existing BacktestRunner and AppSettings.
No web services or market-data assumptions.
"""

from __future__ import annotations

import json
import logging
import os
import traceback
import uuid
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from datetime import timedelta
from itertools import product
from dataclasses import fields, replace
from pathlib import Path
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from PySide6.QtCore import QDate, QIODeviceBase, QSaveFile, QThread, Qt, Signal, QObject, Slot
from threading import Event
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QLayout,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from backend.settings.app_settings import AppSettings, validate_market_data_policy
from backend.research.batch_research_result import save_batch_result
from backend.backtest.benchmark_analysis import BENCHMARK_KEY, normalize_benchmark, benchmark_metrics, relative_metrics, hold_key, buy_and_hold
from frontend.charts.performance_charts import PerformanceCharts
from frontend.charts.indicator_chart import IndicatorChart
from backend.backtest.backtest_environment import (
    load_environment,
    save_environment,
)
from backend.backtest.backtest_runner import BacktestRunner, BacktestSummary
from backend.backtest.backtest_task_plan import (
    BacktestTaskGenerator,
    BacktestTaskResult,
    DEFAULT_MAX_TASKS,
    parameter_candidates,
)
from backend.computing.backend_registry import BackendRegistry
from backend.backtest.backtest_batch_executor import BacktestBatchExecutor
from backend.backtest.numerical.numerical_full_result import NumericalFullResult
from backend.computing.computing_profile import ComputingBackend
from backend.backtest.backtest_task import (
    run_backtest_task,
    initialize_backtest_worker,
    run_initialized_backtest_task,
)
from backend.computing.computing_engine import ComputingEngine
from backend.computing.computing_profile import ComputingProfile, ExecutionMode
from backend.strategies.strategy_registry import (
    list_strategies,
    get_strategy_definition,
    validate_strategy_parameters,
    validate_parameter,
    create_strategy_with_parameters,
)
from backend.backtest.backtest_market_adapter import (
    prepare_daily_backtest_bars, daily_coverage_audit, apply_daily_missing_policy,
    classify_daily_rows, attach_daily_issues, expected_daily_sessions,
)
from backend.market.calendar_providers.exchange_provider import fetch_market_calendar
from backend.storage.market_database import (
    DATA_DIRECTORY,
    list_batches,
    query_market_data,
)
from backend.backtest.performance_analysis import analyze_equity, analyze_advanced
from frontend.components.ui_common import (TriStateTable, compact, make_item, color_item, color_label,
                           show_error, install_wheel_guard)
from frontend.charts.equity_chart import EquityChart
from frontend.charts.lightweight_chart import MarketChart
from frontend.components.result_format import display_name
from backend.research.result_filter import parameter_dict, matches_parameters, parameter_sort


__version__ = "1.1.0"

TAIPEI = ZoneInfo("Asia/Taipei")


def parameter_combinations(strategy_key, specifications):
    """Expand and validate parameters with the existing task planner."""
    specs = {
        key: {"mode": mode, "fields": list(fields)}
        for key, (mode, fields) in specifications.items()
    }

    valid, invalid = [], []

    for parameters in parameter_candidates(
        strategy_key, specs,
        max_candidates=DEFAULT_MAX_TASKS,
    ):
        try:
            create_strategy_with_parameters(
                strategy_key, parameters
            )
        except ValueError as exc:
            invalid.append((parameters, str(exc)))
        else:
            valid.append(parameters)

    return valid, invalid


class MarketMissingConfirmation(QObject):
    """Marshal worker confirmation to the GUI thread."""
    requested = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.requested.connect(self._show, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _show(self, request):
        audit, done, reply = request
        try:
            answer = QMessageBox.question(
                self.parent(), "行情缺漏確認",
                f"{audit.get('instrument_id', audit.get('symbol', ''))}\n"
                f"缺漏交易日：{audit.get('missing_dates', [])}\n"
                f"日曆衝突：{audit.get('calendar_conflict_dates', [])}\n"
                f"無效行情：{audit.get('invalid_row_dates', [])}\n"
                "是否排除上述異常並使用其餘已驗證行情？不補造價格。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            reply.append(answer == QMessageBox.StandardButton.Yes)
        finally:
            done.set()

    def confirm(self, audit):
        done, reply = Event(), []
        request = (audit, done, reply)
        if QThread.currentThread() == self.thread():
            self._show(request)
        else:
            self.requested.emit(request)
            done.wait()
        return bool(reply and reply[0])


def load_ioc_sqlite_bars(
    filename: str,
    instrument_id: str,
    source: str,
    batch_id: str,
    delay_seconds: int = 0,
    *, missing_data_policy="strict", policy_source="explicit",
    confirm_missing=None, start=None, end=None, audit_out=None,
) -> tuple[pd.DataFrame, tuple[str, ...]]:
    """Load daily SQLite bars with calendar-validated availability."""

    if type(delay_seconds) is not int or delay_seconds < 0:
        raise ValueError("delay_seconds must be a non-negative integer.")

    if not instrument_id.startswith("TWSE:"):
        raise ValueError("IOC SQLite calendar currently supports TWSE only.")

    data = query_market_data(
        instrument_id=instrument_id,
        source=source,
        filename=filename,
        batch_id=batch_id,
    ).sort_values("timestamp").reset_index(drop=True)

    if data.empty:
        raise ValueError("Selected SQLite batch has no market data.")

    if not data["interval"].eq("1d").all():
        raise ValueError("IOC SQLite loader only supports daily bars.")

    dates = (
        data["timestamp"]
        .dt.tz_convert(TAIPEI)
        .dt.strftime("%Y-%m-%d")
    )

    if dates.duplicated().any():
        raise ValueError("Duplicate market date labels.")

    first = pd.Timestamp(start if start is not None else dates.iloc[0])
    last = pd.Timestamp(end if end is not None else dates.iloc[-1])
    if first > last:
        raise ValueError("Invalid selected calendar range.")
    in_range = dates.between(first.strftime("%Y-%m-%d"), last.strftime("%Y-%m-%d"))
    # Keep predecessor context for the existing legacy SQLite placeholder rule.
    original_data = data
    previous_closes = original_data["close"].shift(1).loc[in_range].reset_index(drop=True)
    data = data.loc[in_range].reset_index(drop=True)
    dates = dates.loc[in_range].reset_index(drop=True)
    if data.empty:
        raise ValueError("No SQLite observations in the selected range.")

    calendar = fetch_market_calendar(
        market="TWSE",
        exchange_code="XTAI",
        start=first.strftime("%Y-%m-%d"),
        end=(last + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
    )

    expected = expected_daily_sessions(calendar, first.date(), last.date())
    keep, issues = classify_daily_rows(
        data, dates.tolist(), expected,
        required_columns=("open", "high", "low", "close", "volume"),
    )
    # Preserve the existing explicitly recognized SQLite legacy placeholder
    # convention. Other priced closed rows go through the selected policy.
    for issue in issues:
        if issue["code"] != "calendar_conflict":
            continue
        index = issue["row_position"]
        row = data.iloc[index]
        prices = pd.to_numeric(row[["open", "high", "low", "close"]], errors="coerce")
        previous = pd.to_numeric(previous_closes.iloc[index], errors="coerce")
        if (pd.notna(previous) and prices.notna().all() and prices.gt(0).all() and prices.lt(float("inf")).all()
                and prices.eq(previous).all() and pd.to_numeric(row["volume"], errors="coerce") == 0):
            issue["code"] = "legacy_sqlite_flat_placeholder"
            issue["requires_policy"] = False
    filtered = data.iloc[keep].copy().reset_index(drop=True)
    if filtered.empty:
        raise ValueError(f"No valid SQLite observations; evidence={issues!r}")

    coverage = daily_coverage_audit(
        dates[keep].tolist(), calendar, first.date(), last.date(),
        policy=missing_data_policy, policy_source=policy_source,
        source="sqlite", instrument=instrument_id,
    )
    attach_daily_issues(coverage, issues)
    exclusions = coverage["exclusions"]
    coverage["retry_count"] = 0
    coverage["retry_note"] = "local immutable batch; no remote retry"
    apply_daily_missing_policy(coverage, confirm_missing)
    if audit_out is not None:
        audit_out.update(coverage)

    prepared = prepare_daily_backtest_bars(
        data=filtered,
        calendar=calendar,
        availability_mode="estimated",
        delay_seconds=delay_seconds,
    )

    return prepared, tuple(exclusions)


def audit_csv_daily_bars(frame, instrument, *, start=None, end=None,
                         missing_data_policy, policy_source, confirm_missing=None,
                         filtered_out=None):
    policy = validate_market_data_policy(missing_data_policy)
    audit = {
        "source_mode": "csv", "instrument_id": instrument,
        "missing_data_policy": policy, "policy_source": policy_source,
        "exclusions": (), "retry_count": 0,
        "retry_note": "local immutable file; no remote retry",
    }
    if not instrument.startswith("TWSE:") or "interval" not in frame.columns:
        audit.update(calendar_validation="unverified",
                     calendar_validation_reason="missing explicit TWSE daily frequency/market metadata",
                     data_complete=None, execution_safety="calendar_unverified")
        return audit
    if not frame["interval"].eq("1d").all():
        audit.update(calendar_validation="unverified",
                     calendar_validation_reason="non-daily or mixed frequency",
                     data_complete=None, execution_safety="calendar_unverified")
        return audit
    for value in frame["timestamp"]:
        if pd.Timestamp(value).tzinfo is None:
            raise ValueError("CSV timestamp requires a timezone.")
    dates = pd.to_datetime(frame["timestamp"], utc=True, errors="raise").dt.tz_convert(TAIPEI).dt.strftime("%Y-%m-%d")
    if dates.empty:
        raise ValueError("No CSV observations.")
    first = pd.Timestamp(start if start is not None else dates.min())
    last = pd.Timestamp(end if end is not None else dates.max())
    calendar = fetch_market_calendar(
        "TWSE", "XTAI", first.strftime("%Y-%m-%d"),
        (last + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
    )
    if not dates.between(first.strftime("%Y-%m-%d"), last.strftime("%Y-%m-%d")).all():
        raise ValueError("CSV date outside selected range.")
    expected = expected_daily_sessions(calendar, first.date(), last.date())
    # Preserve CSV exact original numeric representations and time semantics.
    # The runner requires open/close; validate other OHLCV fields when present.
    required = ["open", "close"] + [c for c in ("high", "low", "volume") if c in frame]
    keep, issues = classify_daily_rows(frame, dates.tolist(), expected, required_columns=required)
    if not keep.any():
        raise ValueError(f"No valid CSV observations; evidence={issues!r}")
    audit.update(daily_coverage_audit(
        dates.iloc[keep].tolist(), calendar, first.date(), last.date(),
        policy=policy, policy_source=policy_source,
        source="csv", instrument=instrument,
    ))
    attach_daily_issues(audit, issues)
    audit["validated_price_fields"] = required
    audit["ohlcv_validation"] = "full" if len(required) == 5 else "partial_schema"
    apply_daily_missing_policy(audit, confirm_missing)
    if filtered_out is not None:
        filtered_out.append(frame.iloc[keep].copy())
    elif issues:
        # An audit-only caller must not interpret exclusions as permission to
        # run the original frame. Return explicit kept positions as evidence.
        audit["kept_row_positions"] = [int(i) for i in keep.nonzero()[0]]
    return audit


class BacktestWorker(QThread):
    succeeded = Signal(object)
    batch_succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)
    audit = Signal(object)
    market_data = Signal(object)
    phase = Signal(str)

    def __init__(
        self,
        filename: str,
        instrument: str,
        strategy_mode: str,
        quantity: int,
        initial_cash: str,
        commission: str,
        sell_tax: str,
        filter_dates: bool,
        start: date,
        end: date,
        parent: QWidget | None = None,
        source_mode: str = "csv",
        database_filename: str = "",
        batch_selection: tuple[str, str, str] | None = None,
        delay_seconds: int = 0,
        download_symbol: str = "",
        missing_data_policy: str = "strict",
        strategy_parameters: dict[str, object] | None = None,
        parameter_sets: list[dict[str, object]] | None = None,
        execution_mode: ExecutionMode | str = ExecutionMode.SEQUENTIAL,
        max_workers: int = 1,
        backend: str = "python",
        batch_size: int = 8,
        result_mode: str = "full",
        instruments=None,
        strategy_entries=None,
        policy_source="explicit", confirm_missing=None, error_policy="strict",
        position_management=None, benchmark=None, cache_settings=None,
    ) -> None:
        super().__init__(parent)
        self.filename = filename
        self.instrument = instrument
        self.strategy_mode = strategy_mode
        self.quantity = quantity
        self.initial_cash = initial_cash
        self.commission = commission
        self.sell_tax = sell_tax
        self.filter_dates = filter_dates
        self.start_date = start
        self.end_date = end
        self.source_mode = source_mode
        self.database_filename = database_filename
        self.batch_selection = batch_selection
        self.delay_seconds = delay_seconds
        self.download_symbol = download_symbol
        self.missing_data_policy = validate_market_data_policy(missing_data_policy)
        self.policy_source = policy_source
        self.confirm_missing = confirm_missing
        self.error_policy = error_policy
        self.position_management = position_management
        self.cache_settings = cache_settings
        self.benchmark = normalize_benchmark(benchmark)
        self.strategy_parameters = (
            dict(strategy_parameters)
            if strategy_parameters is not None
            else {"quantity": quantity}
        )
        self.parameter_sets = parameter_sets
        self.execution_mode = ExecutionMode(execution_mode)
        self.max_workers = max_workers
        self.backend = backend
        self.batch_size = batch_size
        self.result_mode = result_mode
        self.instruments = list(
            instruments or [self.instrument]
        )
        self.strategy_entries = strategy_entries
        print(
            f"[DEBUG][Computing] BacktestWorker execution_mode={self.execution_mode.value!r} "
            f"max_workers={self.max_workers!r}", flush=True,
        )

    def _load_market(self, instrument):
        audit_info = {}

        def capture(details):
            audit_info.update(details)

        download_symbol = (
            instrument.removeprefix("TWSE:") + ".TW"
            if self.source_mode == "yfinance"
            else ""
        )

        if self.source_mode == "yfinance":
            from backend.market.yfinance_backtest import download_twse_snapshot, YFinanceDataError
            from backend.market.provider_cache import cache_options
            options = cache_options(self.cache_settings if self.cache_settings is not None else AppSettings().effective())
            self.phase.emit("正在讀取／下載並驗證 yfinance 日線……")
            try:
                frame, audit = download_twse_snapshot(
                    download_symbol,
                    self.start_date,
                    self.end_date,
                    missing_data_policy=self.missing_data_policy,
                    policy_source=self.policy_source, confirm_missing=self.confirm_missing,
                    **options,
                )
            except YFinanceDataError as exc:
                logging.getLogger(__name__).exception(
                    "yfinance download or validation failed"
                )
                raise ValueError(str(exc)) from exc

            if not frame["instrument_id"].eq(instrument).all():
                raise ValueError(
                    "下載股票代碼與回測標的不一致。"
                )

            missing_dates = audit.get("missing_dates", [])

            if missing_dates:
                audit["execution_safety"] = "missing_sessions_skipped"
                audit["warnings"] = [
                    "行情存在缺漏，使用已取得的行情進行回測。",
                    "缺漏日可能出現未觀察到的交易訊號或價格變動，並影響成交與績效。",
                    "缺漏日不會填入虛構數值。",
                    "Sharpe 依已觀察日報酬估計，缺漏可能影響年化。",
                ]
            else:
                audit["execution_safety"] = "complete"
                audit["warnings"] = []

            capture(audit)
            self.phase.emit("行情驗證完成，正在執行回測……")
        elif self.source_mode == "sqlite":
            if (
                not self.database_filename
                or self.batch_selection is None
                or len(self.batch_selection) != 3
            ):
                raise ValueError("未選擇有效的 SQLite 行情批次。")

            selected_instrument, source, batch_id = (
                self.batch_selection
            )

            if instrument != selected_instrument:
                raise ValueError(
                    "回測股票代碼與 SQLite 批次不一致。"
                )

            frame, exclusions = load_ioc_sqlite_bars(
                filename=self.database_filename,
                instrument_id=selected_instrument,
                source=source,
                batch_id=batch_id,
                delay_seconds=self.delay_seconds,
                missing_data_policy=self.missing_data_policy,
                policy_source=self.policy_source, confirm_missing=self.confirm_missing,
                start=self.start_date if self.filter_dates else None,
                end=self.end_date if self.filter_dates else None,
                audit_out=audit_info,
            )

            capture({
                "source_mode": "sqlite",
                "database": self.database_filename,
                "batch_id": batch_id,
                "availability": (
                    "estimated:calendar_close_plus_delay:"
                    f"{self.delay_seconds}s"
                ),
                "exclusions": exclusions,
            })

        elif self.source_mode == "csv":
            frame = pd.read_csv(
                self.filename,
                dtype={
                    "instrument_id": "string",
                    "open": "string",
                    "close": "string",
                },
            )
            capture({
                "source_mode": "csv",
                "exclusions": (),
            })

        else:
            raise ValueError(
                f"不支援的資料來源：{self.source_mode}"
            )

        if self.source_mode == "csv":
            if "instrument_id" not in frame.columns:
                raise ValueError("CSV 缺少股票識別欄位。")
            frame = frame.loc[
                frame["instrument_id"].eq(instrument)
            ].copy()

        if self.filter_dates:
            if self.start_date > self.end_date:
                raise ValueError(
                    "回測開始日期不得晚於結束日期。"
                )

            if self.source_mode in ("sqlite", "yfinance"):
                local_dates = pd.to_datetime(
                    frame["trading_date"],
                    errors="raise",
                ).dt.date
            else:
                for value in frame["timestamp"]:
                    ts = pd.Timestamp(value)
                    if ts.tzinfo is None:
                        raise ValueError(
                            "timestamp 必須包含時區。"
                        )

                local_dates = pd.to_datetime(
                    frame["timestamp"],
                    utc=True,
                ).dt.tz_convert(TAIPEI).dt.date

            mask = (
                (local_dates >= self.start_date)
                & (local_dates <= self.end_date)
            )
            frame = frame.loc[mask].copy()

            # A selected trading date must not silently admit execution or
            # delayed publication events outside the requested date window.
            for column in ("open_at", "timestamp", "available_at"):
                event_dates = pd.to_datetime(
                    frame[column], utc=True, errors="raise"
                ).dt.tz_convert(TAIPEI).dt.date
                if not event_dates.between(self.start_date, self.end_date).all():
                    raise ValueError(
                        f"{column} 含日期篩選範圍外事件；"
                        "請擴大期間或確認公布時間，未自動忽略事件。"
                    )

        if frame.empty:
            raise ValueError(
                "選取期間沒有可供回測的行情資料。"
            )


        if self.source_mode == "csv":
            filtered = []
            capture(audit_csv_daily_bars(
                frame, instrument,
                start=self.start_date if self.filter_dates else None,
                end=self.end_date if self.filter_dates else None,
                missing_data_policy=self.missing_data_policy,
                policy_source=self.policy_source, confirm_missing=self.confirm_missing,
                filtered_out=filtered,
            ))
            if filtered:
                frame = filtered[0]
        audit_info["policy_source"] = self.policy_source
        if audit_info.get("missing_dates"):
            audit_info["execution_safety"] = "missing_sessions_skipped"
            audit_info["warnings"] = [
                "Missing sessions are not filled; execution and metrics may be affected.",
                "Sharpe uses successive observed daily returns; gaps may affect annualization.",
            ]
        return frame, audit_info

    def _make_plans(self):
        entries = self.strategy_entries

        if entries is None:
            entries = [{
                "strategy_key": self.strategy_mode,
                "parameter_sets": (
                    self.parameter_sets
                    if self.parameter_sets is not None
                    else [self.strategy_parameters]
                ),
                "backend": self.backend,
            }]

        grouped = {}
        for entry in entries:
            backend = entry["backend"]
            grouped.setdefault(backend, []).append({
                "strategy_key": entry["strategy_key"],
                "parameter_sets": entry["parameter_sets"],
            })

        plans = []
        for backend, strategies in grouped.items():
            settings = {
                "initial_cash": self.initial_cash,
                "commission_rate": self.commission,
                "sell_tax_rate": self.sell_tax,
                "backend": backend,
                "result_mode": self.result_mode,
                "allow_backend_fallback": False,
                "verify_signals": False,
                "legacy_full_result": False,
                "position_management": self.position_management,
            }

            plan = BacktestTaskGenerator().generate(
                instruments=self.instruments,
                strategies=strategies,
                settings=settings,
            )
            plans.append((backend, plan))

        if sum(p.task_count for _, p in plans) > DEFAULT_MAX_TASKS:
            raise ValueError("總回測任務數超出系統上限。")

        return plans

    def _check_backend_compatibility(self, plans):
        registry = None

        for backend_name, plan in plans:
            if backend_name == "python":
                continue

            if registry is None:
                registry = BackendRegistry()
                registry.discover()

            backend = registry.create_backend(backend_name)
            if not backend.is_available():
                raise ValueError(
                    f"運算後端 {backend_name} 目前不可用。"
                )

            checked = set()

            for task in plan.tasks:
                identity = (
                    task.strategy_key,
                    task.parameter_items,
                )

                if identity in checked:
                    continue

                strategy = create_strategy_with_parameters(
                    task.strategy_key, task.parameters
                )

                if not backend.execute(
                    "supports_strategy", strategy
                ):
                    definition = get_strategy_definition(
                        task.strategy_key
                    )
                    raise ValueError(
                        f"策略「{definition.label}」與 "
                        f"{backend_name} 後端不相容。\n"
                        f"參數：{task.parameters}\n"
                        "請為該策略選擇相容後端。"
                    )

                checked.add(identity)

    def run(self):
        try:
            started = monotonic()

            self.phase.emit("正在驗證回測任務及運算後端……")
            plans = self._make_plans()
            self._check_backend_compatibility(plans)

            total = sum(
                plan.task_count for _, plan in plans
            )

            markets = {}
            audits = {}

            for index, instrument in enumerate(self.instruments):
                self.phase.emit(
                    f"正在取得行情 {index + 1}/"
                    f"{len(self.instruments)}：{instrument}"
                )
                try:
                    frame, audit = self._load_market(instrument)
                except ValueError as exc:
                    if self.error_policy == "strict":
                        raise
                    audits[instrument] = {
                        "instrument_id": instrument,
                        "source_mode": self.source_mode,
                        "missing_data_policy": self.missing_data_policy,
                        "policy_source": self.policy_source,
                        "execution_safety": "isolated_task_failure",
                        "error": str(exc),
                    }
                else:
                    markets[instrument] = frame
                    audits[instrument] = audit

            # Reuse prepared stock bars; cache one holding curve per instrument.
            holding_frames = {}
            for instrument, frame in markets.items():
                try:
                    holding_frames[hold_key(instrument)] = buy_and_hold(frame, self.initial_cash, self.commission)
                except Exception as exc:
                    audits[hold_key(instrument)] = {"error": str(exc)}
            data_seconds = monotonic() - started
            execution_started = monotonic()

            records = []
            completed_before = 0

            for backend, plan in plans:
                original_plan = plan
                invalid = [task for task in plan.tasks if task.instrument not in markets]
                valid = [task for task in plan.tasks if task.instrument in markets]
                failed_records = [
                    BacktestTaskResult(task=task, result=None,
                        error=audits[task.instrument]["error"])
                    for task in invalid
                ]
                if not valid:
                    records.extend(failed_records)
                    completed_before += original_plan.task_count
                    self.progress.emit(completed_before, total)
                    continue
                if invalid:
                    changes = {"tasks": tuple(valid) if isinstance(plan.tasks, tuple) else valid}
                    if any(field.name == "instruments" for field in fields(plan)):
                        current = plan.instruments
                        items = [symbol for symbol in current if symbol in markets]
                        changes["instruments"] = tuple(items) if isinstance(current, tuple) else items
                    plan = replace(plan, **changes)
                mode = (
                    ExecutionMode.SEQUENTIAL
                    if plan.task_count == 1
                    else self.execution_mode
                )

                workers = (
                    1 if mode == ExecutionMode.SEQUENTIAL
                    else self.max_workers
                )

                profile = ComputingProfile(
                    backend=ComputingBackend(backend),
                    execution=mode,
                    max_workers=workers,
                    batch_size=self.batch_size,
                )

                offset = completed_before + len(invalid)

                def progress(completed, _total):
                    done = offset + completed
                    self.phase.emit(
                        f"已完成回測 {done} / {total} 組"
                    )
                    self.progress.emit(done, total)

                self.phase.emit(
                    f"正在使用 {backend} 執行 "
                    f"{plan.task_count} 組回測"
                )

                with BacktestBatchExecutor(
                    markets, profile
                ) as executor:
                    report = executor.execute(
                        plan,
                        batch_size=self.batch_size,
                        progress_callback=progress,
                    )

                group_records = {
                    item.task_id: item for item in [*report["results"], *failed_records]
                }
                records.extend(group_records[task.task_id] for task in original_plan.tasks)
                completed_before += original_plan.task_count

                self.progress.emit(
                    completed_before, total
                )

                print(
                    "[GUI plan] "
                    f"backend={backend} "
                    f"mode={mode.value} "
                    f"workers={workers} "
                    f"tasks={plan.task_count} "
                    f"success={report['success_count']} "
                    f"failed={report['failed_count']}",
                    flush=True,
                )

            success = sum(
                item.success for item in records
            )

            print(
                "[GUI timing] "
                f"data_seconds={data_seconds:.6f} "
                f"execution_seconds="
                f"{monotonic()-execution_started:.6f} "
                f"tasks={total} "
                f"success={success} "
                f"failed={total-success}",
                flush=True,
            )

            self.audit.emit({
                "by_instrument": audits
            })

            # Keep shared market frames in queued DuckDB too; copy once per ENV.
            saved_markets = {key: frame.copy(deep=True) for key, frame in markets.items()}
            saved_markets.update({k: v for k, v in holding_frames.items() if v is not None})
            self.market_data.emit(saved_markets)

            if total == 1:
                item = records[0]
                if not item.success:
                    if getattr(self, "research_queue_mode", False):
                        self.batch_succeeded.emit(records)
                        return
                    raise RuntimeError(item.error)
                self.succeeded.emit(item)
            else:
                self.batch_succeeded.emit(records)

        except ValueError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit(traceback.format_exc())



class BacktestPage(QWidget):
    """Native backtest operation and result viewing widget."""

    def __init__(
        self,
        settings: AppSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        install_wheel_guard()
        self.settings = settings
        self.result: Any = None
        self._worker: BacktestWorker | None = None
        self._started_at: float | None = None
        self._market_frame: pd.DataFrame | None = None
        self._batch_results = []
        self._environment_missing_data_policy = None
        self._environment_position_management = None
        self._environment_benchmark = None
        self._benchmark_frame = None
        self._benchmark_metrics = {}
        self._queue_owner = None
        self._queue_environment_path = None
        self._queue_error = None
        self._queue_saved_result = None
        self._research_records = []
        self._research_environment = None
        self._research_computing = None

        font = self.font()
        font.setPointSize(10)
        self.setFont(font)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        parameters = QGroupBox("股票回測")

        columns = QHBoxLayout(parameters)
        columns.setSpacing(10)

        form = QFormLayout()
        middle_form = QFormLayout()
        secondary_form = QFormLayout()

        form.setSpacing(6)
        secondary_form.setSpacing(6)
        for column in (
            form, middle_form, secondary_form
        ):
            column.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
            )

        left_group = QGroupBox("股票與資料來源")
        left_group.setLayout(form)

        middle_group = QGroupBox("回測與運算設定")
        middle_group.setLayout(middle_form)

        right_group = QGroupBox("策略與參數")
        right_group.setLayout(secondary_form)

        columns.addWidget(left_group, 2)
        columns.addWidget(middle_group, 2)
        columns.addWidget(right_group, 3)

        middle_form.setFormAlignment(
            Qt.AlignmentFlag.AlignTop
        )
        middle_form.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapLongRows
        )
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        secondary_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapLongRows
        )
        secondary_form.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapLongRows
        )

        source_row = QHBoxLayout()

        self.data_source = QComboBox()
        self.data_source.addItem("SQLite 資料庫", "sqlite")
        self.data_source.addItem("本機 CSV", "csv")
        self.data_source.addItem("yfinance（直接下載）", "yfinance")
        self.data_source.setCurrentIndex(self.data_source.findData("yfinance"))
        compact(self.data_source, 22)
        source_row.addWidget(self.data_source)
        source_row.addStretch(1)

        form.addRow("資料來源", source_row)

        database_row = QHBoxLayout()
        self.database = QComboBox()
        database_row.addWidget(self.database, 1)
        self.refresh_databases = QPushButton("更新資料庫")
        self.refresh_databases.clicked.connect(
            self._refresh_databases
        )
        database_row.addWidget(self.refresh_databases)
        form.addRow("SQLite 資料庫", database_row)

        batch_row = QHBoxLayout()

        self.batch = QComboBox()
        batch_row.addWidget(self.batch, 1)

        self.refresh_batches = QPushButton("更新批次")
        self.refresh_batches.clicked.connect(
            self._refresh_batches
        )
        batch_row.addWidget(self.refresh_batches)

        form.addRow("行情批次", batch_row)

        file_row = QHBoxLayout()
        self.file_field = QLineEdit()
        self.file_field.setPlaceholderText(
            "選擇包含時間欄位的本機行情 CSV"
        )
        file_row.addWidget(self.file_field)

        self.browse = QPushButton("瀏覽")
        self.browse.clicked.connect(self._choose_file)
        file_row.addWidget(self.browse)
        form.addRow("CSV 行情檔案", file_row)
        self._source_form = form
        self._database_row = database_row
        self._batch_row = batch_row
        self._file_row = file_row

        self.instrument = QLineEdit()
        self.instrument.setText(
            self.settings.effective()
            .get("market", {})
            .get("default_instrument", "2330.TW")
        )
        form.addRow("股票代碼", self.instrument)

        self.stock_panel = QWidget()
        stock_layout = QVBoxLayout(self.stock_panel)
        stock_layout.setContentsMargins(0, 0, 0, 0)

        self.stock_list = QListWidget()
        self.stock_list.setMinimumHeight(100)

        stock_layout.addWidget(self.stock_list)

        stock_buttons = QHBoxLayout()

        self.add_stock_button = QPushButton("新增")
        self.remove_stock_button = QPushButton("移除")

        stock_buttons.addWidget(self.add_stock_button)
        stock_buttons.addWidget(self.remove_stock_button)

        stock_layout.addLayout(stock_buttons)

        self.stock_help = QLabel(
            "輸入股票代碼後按新增。清單為空時，"
            "使用上方單一股票代碼。"
        )
        self.stock_help.setWordWrap(True)
        stock_layout.addWidget(self.stock_help)

        form.addRow(self.stock_panel)

        self.add_stock_button.clicked.connect(
            self._add_stock
        )
        self.remove_stock_button.clicked.connect(
            self._remove_stock
        )
        self.stock_list.itemChanged.connect(
            self._refresh_task_count
        )
        self.instrument.textChanged.connect(
            self._refresh_task_count
        )

        self.strategy = QComboBox(self)
        self.strategy.hide()

        for definition in list_strategies():
            self.strategy.addItem(
                definition.label,
                definition.key,
            )

        # Keep a hidden selection model for the existing ENV serializer.
        self._strategy_editors = {}
        self._strategy_parameter_inputs = {}

        from frontend.components.result_format import WrappingLabel
        self.combination_summary = WrappingLabel()
        secondary_form.addRow(QLabel("參數組合"))
        secondary_form.addRow(self.combination_summary)
        self.combination_preview = QPlainTextEdit()
        self.combination_preview.setReadOnly(True)
        self.combination_preview.setMaximumHeight(120)
        self.combination_preview.setVisible(False)
        self.preview_toggle = QPushButton("顯示／隱藏有效組合")
        self.preview_toggle.setCheckable(True)
        self.preview_toggle.toggled.connect(self.combination_preview.setVisible)
        secondary_form.addRow(self.preview_toggle)
        secondary_form.addRow(self.combination_preview)
        self.invalid_combinations = QPlainTextEdit()
        self.invalid_combinations.setReadOnly(True)
        self.invalid_combinations.setMaximumHeight(120)
        self.invalid_combinations.setVisible(False)
        self.invalid_toggle = QPushButton("顯示／隱藏排除原因")
        self.invalid_toggle.setCheckable(True)
        self.invalid_toggle.toggled.connect(self.invalid_combinations.setVisible)
        secondary_form.addRow(self.invalid_toggle)
        secondary_form.addRow(self.invalid_combinations)

        self._strategy_cache = {}
        self._strategy_backend_cache = {}
        self._strategy_checks = {}

        self._strategy_editor_key = (
            self.strategy.currentData()
        )

        strategy_choices = QWidget()
        choices_layout = QVBoxLayout(strategy_choices)
        choices_layout.setContentsMargins(0, 0, 0, 0)

        self._strategy_groups = {}
        for definition in list_strategies():
            key = definition.key
            group = QWidget()
            group_layout = QVBoxLayout(group)
            group_layout.setContentsMargins(0, 0, 0, 0)
            header = QHBoxLayout()
            check = QCheckBox(definition.label)
            check.setChecked(key == self._strategy_editor_key)
            check.toggled.connect(self._refresh_task_count)
            header.addWidget(check)
            header.addStretch(1)
            toggle = QPushButton("參數")
            toggle.setCheckable(True)
            header.addWidget(toggle)
            group_layout.addLayout(header)
            panel = QWidget()
            panel_form = QFormLayout(panel)
            panel_form.setContentsMargins(8, 0, 0, 0)
            panel_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            backend = QComboBox()
            for label, value in (("沿用全域設定", "global"), ("Python", "python"),
                                 ("NumPy", "numpy"), ("Numba", "numba")):
                backend.addItem(label, value)
            panel_form.addRow("運算後端", backend)
            group_layout.addWidget(panel)
            toggle.toggled.connect(panel.setVisible)
            toggle.toggled.connect(lambda expanded, k=key: self.strategy.setCurrentIndex(self.strategy.findData(k)) if expanded else None)
            toggle.setChecked(key == self._strategy_editor_key)
            panel.setVisible(toggle.isChecked())
            self._strategy_groups[key] = (panel, panel_form, backend, toggle)
            choices_layout.addWidget(group)
            self._strategy_checks[key] = check

        secondary_form.insertRow(0, "啟用策略", strategy_choices)
        self.strategy.currentIndexChanged.connect(self._switch_strategy_editor)

        self.task_count_label = WrappingLabel()

        middle_form.addRow(QLabel("總回測任務"))
        middle_form.addRow(self.task_count_label)

        self._update_strategy_parameters()

        legacy = self.settings.effective().get("backtest", {})

        self.initial_cash = QLineEdit(
            str(legacy.get("initial_cash", "1000000"))
        )
        self.commission = QLineEdit(
            str(legacy.get("commission_rate", "0"))
        )
        self.sell_tax = QLineEdit(
            str(legacy.get("sell_tax_rate", "0"))
        )

        middle_form.addRow("初始資金", self.initial_cash)
        middle_form.addRow("手續費率", self.commission)
        middle_form.addRow("賣出交易稅率", self.sell_tax)
        self.position_box = QGroupBox("全域資金控制")
        position_form = QFormLayout(self.position_box)
        position_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.position_enabled = QCheckBox("啟用全域資金控制")
        position_form.addRow(self.position_enabled)
        self.position_mode = QComboBox()
        for label, key in (("指定股數", "quantity"), ("指定資金比例", "ratio"), ("指定金額", "amount")):
            self.position_mode.addItem(label, key)
        position_form.addRow("控制方式", self.position_mode)
        self.position_fields = {}
        for key, label in (("quantity", "單次交易股數"), ("buy_pct", "買進比例 (%)"), ("sell_pct", "賣出持股 (%)"), ("amount", "單次交易金額")):
            field = QLineEdit()
            position_form.addRow(label, field)
            self.position_fields[key] = (position_form.labelForField(field), field)
        self.position_basis = QComboBox()
        for label, key in (("當前可用資金", "available"), ("初始資金", "initial"), ("當前資產淨值", "equity")):
            self.position_basis.addItem(label, key)
        position_form.addRow("資金計算基準", self.position_basis)
        self.position_basis_label = position_form.labelForField(self.position_basis)
        self.position_management_label = WrappingLabel()
        position_form.addRow(self.position_management_label)
        middle_form.addRow(self.position_box)
        self.position_enabled.toggled.connect(self._position_control_changed)
        self.position_mode.currentIndexChanged.connect(self._position_control_changed)
        self.position_basis.currentIndexChanged.connect(self._position_control_changed)
        for _, field in self.position_fields.values():
            field.textChanged.connect(self._position_control_changed)
        self._refresh_position_management_label()

        self.computing_mode_label = QLabel()
        self.computing_workers_label = QLabel()
        middle_form.addRow("批次運算模式", self.computing_mode_label)
        middle_form.addRow("平行工作單元", self.computing_workers_label)
        self._update_computing_display(self.settings.load_global()["computing"])

        dates_row = QVBoxLayout()
        date_range_row = QHBoxLayout()
        self.filter_dates = QCheckBox("啟用日期篩選")
        dates_row.addWidget(self.filter_dates)

        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("yyyy-MM-dd")
        self.start_date.setDate(QDate.currentDate().addYears(-10))
        compact(self.start_date, 13)
        date_range_row.addWidget(self.start_date)

        date_range_row.addWidget(QLabel("至"))

        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDisplayFormat("yyyy-MM-dd")
        self.end_date.setDate(QDate.currentDate())
        compact(self.end_date, 13)
        date_range_row.addWidget(self.end_date)
        date_range_row.addStretch(1)

        self.start_date.setEnabled(False)
        self.end_date.setEnabled(False)
        self.filter_dates.toggled.connect(
            self.start_date.setEnabled
        )
        self.filter_dates.toggled.connect(
            self.end_date.setEnabled
        )

        dates_row.addLayout(date_range_row)

        quick_dates = QHBoxLayout()
        self.date_shortcuts = {}

        for years in (1, 3, 5, 10):
            button = QPushButton(f"{years} 年")
            button.setToolTip(f"設定最近 {years} 年")
            button.clicked.connect(
                lambda checked=False, n=years:
                self._set_recent_years(n)
            )
            quick_dates.addWidget(button)
            self.date_shortcuts[years] = button

        quick_dates.addStretch(1)
        dates_row.addLayout(quick_dates)
        middle_form.addRow("回測期間", dates_row)

        root.addWidget(parameters)
        self._operation_layout = root
        control_panel = QWidget()
        controls = QHBoxLayout(control_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        self._queue_lock_widgets = [parameters, control_panel]

        self.run_button = QPushButton("執行回測")
        self.run_button.clicked.connect(self._execute)
        controls.addWidget(self.run_button)

        self.import_environment_button = QPushButton("匯入環境檔")
        self.import_environment_button.clicked.connect(
            self._import_environment
        )
        controls.addWidget(self.import_environment_button)
        self.import_result_button = QPushButton("匯入結果")
        self.import_result_button.clicked.connect(lambda: self.window()._open_imported_results())
        controls.addWidget(self.import_result_button)
        self.add_current_task_button = QPushButton("將當前環境加入任務")
        self.add_current_task_button.clicked.connect(lambda: self.task_queue.add_current())
        controls.addWidget(self.add_current_task_button)

        self.export_environment_button = QPushButton("匯出環境檔")
        self.export_environment_button.clicked.connect(
            self._export_environment
        )
        controls.addWidget(self.export_environment_button)
        self.environment_manager_button=QPushButton("ENV 管理")
        self.environment_manager_button.clicked.connect(self._open_environment_manager)
        controls.addWidget(self.environment_manager_button)
        self.time_split_button=QPushButton("時間分割")
        self.time_split_button.clicked.connect(self._open_time_split)
        controls.addWidget(self.time_split_button)

        self.export_fills = QPushButton("匯出成交紀錄")
        self.export_fills.clicked.connect(
            lambda: self._export("fills")
        )
        self.export_fills.setEnabled(False)
        controls.addWidget(self.export_fills)

        self.export_equity = QPushButton("匯出資產曲線")
        self.export_equity.clicked.connect(
            lambda: self._export("equity")
        )
        self.export_equity.setEnabled(False)
        controls.addWidget(self.export_equity)

        self.export_report = QPushButton("匯出研究報告")
        self.export_report.setEnabled(False)
        self.export_report.clicked.connect(
            self._export_research_report
        )
        controls.addWidget(self.export_report)

        self.export_batch_button = QPushButton("匯出批次績效")
        self.export_batch_button.setEnabled(False)
        self.export_batch_button.clicked.connect(
            self._export_batch_research_result
        )
        controls.addWidget(self.export_batch_button)

        root.addWidget(control_panel)

        self.status_label = QLabel("尚未執行回測")
        self.status_label.setWordWrap(True)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("尚未執行")

        self.eta_label = QLabel(
            "已執行時間：00:00:00　預估剩餘時間：--"
        )

        progress_layout = QHBoxLayout()
        progress_layout.setSpacing(10)
        self.status_label.setMinimumWidth(80)
        self.status_label.setMaximumWidth(140)
        self.progress_bar.setMinimumWidth(120)
        self.progress_bar.setMaximumHeight(24)
        self.eta_label.setWordWrap(True)
        self.eta_label.setMinimumWidth(120)
        self.status_label.setMaximumWidth(16777215)
        self.eta_label.setMinimumWidth(0)

        status_row = QHBoxLayout()
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.eta_label)

        root.addLayout(status_row)
        progress_layout.addWidget(self.progress_bar, 1)
        root.addLayout(progress_layout)

        self.summary = QLabel("尚未執行回測，請至「股票回測」設定參數並執行。")
        self.summary.setWordWrap(True)

        self.performance_summary = QLabel("尚無績效分析資料")
        self.performance_summary.setWordWrap(True)
        for label in (self.summary, self.performance_summary):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.selected_result_label = QLabel("目前顯示：尚無回測結果")
        self.selected_result_label.setWordWrap(True)
        self.selected_result_label.setTextFormat(Qt.TextFormat.PlainText)
        self.selected_result_label.setStyleSheet("font-weight: bold; padding: 4px;")
        root.addWidget(self.selected_result_label)
        self.performance_panel = QWidget()
        metrics = QGridLayout(self.performance_panel)
        metrics.setContentsMargins(0, 0, 0, 0)
        self.metric_values = {}
        for index, title in enumerate((
            "總報酬率", "最大回撤", "年化複合報酬率", "夏普比率",
            "交易次數", "勝率", "平均交易報酬", "獲利因子",
            "年度平均交易次數", "年度交易次數中位數",
        )):
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(4, 3, 4, 3)
            cell_layout.addWidget(QLabel(title))
            value = QLabel("不適用")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cell_layout.addWidget(value)
            metrics.addWidget(cell, index // 4, index % 4)
            self.metric_values[title] = value

        self.benchmark_panel = QGroupBox("個股 Buy and Hold 相對績效")
        self.benchmark_panel.setCheckable(True)
        self.benchmark_panel.setChecked(True)
        benchmark_layout = QVBoxLayout(self.benchmark_panel)
        self.benchmark_summary = QLabel("尚無個股基準資料")
        self.benchmark_summary.setWordWrap(True)
        benchmark_layout.addWidget(self.benchmark_summary)
        self.benchmark_summary.show()
        self.benchmark_panel.toggled.connect(self.benchmark_summary.setVisible)
        root.addWidget(self.benchmark_panel)
        self.results_tabs = QTabWidget()
        results = self.results_tabs
        results.setMinimumHeight(380)

        self.fills_table = TriStateTable()
        self.equity_table = TriStateTable()
        self.rejections_table = TriStateTable()
        self.batch_table = TriStateTable()
        self.batch_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.batch_table.cellClicked.connect(self._select_batch_result)
        self.batch_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.batch_table.horizontalHeader().sectionClicked.connect(lambda *_: self._filter_batch_rows())
        self._saved_rows = []
        self._selected_result_index = None
        self.batch_result_page = QWidget()
        batch_layout = QVBoxLayout(self.batch_result_page)
        self.batch_class = QTabBar()
        for name in ("不分類", "依股票分類", "依策略分類", "依參數分類"):
            self.batch_class.addTab(name)
        batch_layout.addWidget(self.batch_class)
        filter_row = QHBoxLayout()
        self.batch_run_filter = QComboBox()
        self.batch_group_filter = QComboBox()
        self.batch_group_filter.setEditable(True)
        self.batch_group_filter.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.batch_count_label = QLabel()
        self.batch_parameter_fields = {}
        self.batch_parameter_host = QWidget()
        self.batch_parameter_form = QFormLayout(self.batch_parameter_host)
        self.batch_parameter_form.setContentsMargins(0,0,0,0)
        self.batch_parameter_host.hide()
        self.batch_group_label=QLabel("分類")
        for title, widget in ((QLabel("批次"), self.batch_run_filter), (self.batch_group_label, self.batch_group_filter)):
            filter_row.addWidget(title); filter_row.addWidget(widget, 1)
        filter_row.addWidget(self.batch_count_label)
        batch_layout.addLayout(filter_row)
        batch_layout.addWidget(self.batch_parameter_host)
        batch_layout.addWidget(self.batch_table, 1)
        self.batch_class.currentChanged.connect(self._refresh_batch_groups)
        self.batch_run_filter.currentIndexChanged.connect(self._refresh_batch_groups)
        self.batch_group_filter.currentTextChanged.connect(self._batch_group_changed)
        self.equity_chart = EquityChart()
        self.performance_charts = PerformanceCharts()
        self.indicator_chart = IndicatorChart()
        self.market_chart = MarketChart()

        details = QWidget()
        details_layout = QVBoxLayout(details)
        details_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        details_layout.setSpacing(12)

        trade_group = QGroupBox("交易結果")
        trade_layout = QVBoxLayout(trade_group)
        trade_layout.addWidget(self.summary)
        details_layout.addWidget(trade_group)

        performance_group = QGroupBox("績效摘要")
        performance_layout = QVBoxLayout(performance_group)
        performance_layout.addWidget(self.performance_summary)
        details_layout.addWidget(performance_group)

        quality_group = QGroupBox("行情資料品質")
        quality_layout = QVBoxLayout(quality_group)

        self.data_quality_summary = QLabel(
            "尚無行情資料品質紀錄"
        )
        self.data_quality_summary.setWordWrap(True)
        self.data_quality_summary.setTextFormat(
            Qt.TextFormat.PlainText
        )
        self.data_quality_summary.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        quality_layout.addWidget(self.data_quality_summary)
        details_layout.addWidget(quality_group)

        technical_group = QGroupBox("原始技術紀錄")
        technical_layout = QVBoxLayout(technical_group)

        self.audit_toggle = QPushButton(
            "顯示／隱藏完整技術紀錄"
        )
        self.audit_toggle.setCheckable(True)
        self.audit_toggle.setChecked(False)
        self.audit_toggle.setText("顯示進階技術紀錄")
        technical_layout.addWidget(self.audit_toggle)

        self.audit_raw = QPlainTextEdit()
        self.audit_raw.setReadOnly(True)
        self.audit_raw.setMaximumHeight(250)
        self.audit_raw.setPlaceholderText(
            "尚無技術紀錄"
        )
        self.audit_raw.setVisible(False)
        technical_layout.addWidget(self.audit_raw)

        self.audit_toggle.toggled.connect(
            self.audit_raw.setVisible
        )

        details_layout.addWidget(technical_group)

        details_scroll = QScrollArea()
        details_scroll.setWidgetResizable(True)
        details_scroll.setWidget(details)

        results.addTab(self.equity_chart, "績效圖表")
        results.addTab(self.performance_charts, "進階績效圖表")
        results.currentChanged.connect(lambda _: self.performance_charts.draw_if_visible())
        results.addTab(self.batch_result_page, "參數回測結果")
        results.addTab(self.market_chart, "行情與成交")
        results.addTab(self.indicator_chart, "技術指標")
        results.addTab(self.fills_table, "成交紀錄")
        results.addTab(self.equity_table, "資產資料")
        results.addTab(self.rejections_table, "拒絕訂單")
        results.addTab(details_scroll, "回測詳細資料")

        for button in (
            self.run_button,
            self.export_fills,
            self.export_equity,
            self.export_report,
        ):
            button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        controls.setAlignment(Qt.AlignmentFlag.AlignLeft)

        self.data_source.currentIndexChanged.connect(
            self._update_source_controls
        )
        self.database.currentIndexChanged.connect(
            self._refresh_batches
        )
        self._refresh_databases()
        self._update_source_controls()
        self._refresh_task_count()

        for combo in (self.data_source, self.database, self.batch, self.strategy):
            combo.setMinimumWidth(100)
            combo.setMinimumContentsLength(8)
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            if combo is self.data_source:
                compact(combo, 22)
            elif combo is self.strategy:
                combo.setMaximumWidth(16777215)
                combo.setSizePolicy(
                    QSizePolicy.Policy.Expanding,
                    QSizePolicy.Policy.Fixed
                )
                combo.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToContents
                )
            else:
                combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.setToolTip(combo.currentText())
            combo.currentTextChanged.connect(
                lambda text, widget=combo: widget.setToolTip(text)
            )

        for field in (
            self.file_field,
            self.instrument,
            self.initial_cash,
            self.commission,
            self.sell_tax,
        ):
            field.setMinimumWidth(80)
            if field is self.file_field:
                field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            else:
                compact(field, 16 if field is self.initial_cash else 12)
            field.setToolTip(field.text())
            field.textChanged.connect(
                lambda text, widget=field: widget.setToolTip(text)
            )

    def _display_digits(self):
        return int(self.settings.effective().get("indicator_research", {}).get("excel_decimal_places", 2))

    def _display_language(self):
        return self.settings.effective().get("indicator_research", {}).get("excel_language", "zh")

    def _benchmark_config(self):
        return normalize_benchmark(self._environment_benchmark if self._environment_benchmark is not None else self.settings.effective().get("benchmark"))

    def _position_management(self):
        from backend.backtest.position_management import normalize_position_management
        if hasattr(self, "position_enabled"):
            from backend.backtest.position_management import DEFAULT_POSITION_MANAGEMENT
            mode = self.position_mode.currentData()
            enabled = self.position_enabled.isChecked()
            config = dict(DEFAULT_POSITION_MANAGEMENT)
            for key, (_, field) in self.position_fields.items():
                if enabled and (key == mode or (mode == "ratio" and key in ("buy_pct", "sell_pct"))):
                    config[key] = field.text().strip()
            config.update(enabled=enabled, mode=mode, basis=self.position_basis.currentData())
            return normalize_position_management(config)
        return normalize_position_management(self._environment_position_management or self.settings.effective().get("position_management"))

    def _refresh_position_management_label(self):
        if not hasattr(self, "position_enabled"):
            return
        from backend.backtest.position_management import normalize_position_management
        config = normalize_position_management(self._environment_position_management if self._environment_position_management is not None else self.settings.effective().get("position_management"))
        widgets = [self.position_enabled, self.position_mode, self.position_basis] + [field for _, field in self.position_fields.values()]
        previous = [w.blockSignals(True) for w in widgets]
        try:
            self.position_enabled.setChecked(config["enabled"])
            self.position_mode.setCurrentIndex(self.position_mode.findData(config["mode"]))
            self.position_basis.setCurrentIndex(self.position_basis.findData(config["basis"]))
            for key, (_, field) in self.position_fields.items():
                field.setText(config[key])
        finally:
            for w, state in zip(widgets, previous):
                w.blockSignals(state)
        self._position_control_changed()

    def _position_control_changed(self, *_):
        enabled, mode = self.position_enabled.isChecked(), self.position_mode.currentData()
        self.position_mode.setEnabled(enabled)
        for key, (label, field) in self.position_fields.items():
            visible = key == mode or (mode == "ratio" and key in ("buy_pct", "sell_pct"))
            label.setVisible(visible)
            field.setVisible(visible)
            field.setEnabled(enabled)
        for widget in (self.position_basis, self.position_basis_label):
            widget.setVisible(mode == "ratio")
            widget.setEnabled(enabled)
        try:
            self._environment_position_management = self._position_management()
            message = "適用策略使用全域控制；自主且未開放覆寫的策略保留原規則。" if enabled else "全域控制關閉；採用策略原始部位。"
        except ValueError as exc:
            message = "資金控制設定錯誤：" + str(exc)
        self.position_management_label.setText(message)
        self.position_management_label.updateGeometry()
        self.position_box.updateGeometry()

    def attach_task_queue(self, queue):
        self.task_queue = queue
        group = QGroupBox("批次任務")
        layout = QVBoxLayout(group)
        layout.addWidget(queue)
        self._operation_layout.addWidget(group)

    @staticmethod
    def _normalize_symbol(value):
        symbol = value.strip().upper()

        if symbol.isdigit():
            symbol += ".TW"

        if (
            not symbol.endswith(".TW")
            or not symbol[:-3].isdigit()
        ):
            raise ValueError(
                "請輸入 TWSE 股票代碼，例如 2330.TW。"
            )

        return symbol

    def _add_stock(self):
        try:
            symbol = self._normalize_symbol(
                self.instrument.text()
            )

            for index in range(self.stock_list.count()):
                item = self.stock_list.item(index)
                if item.text() == symbol:
                    item.setCheckState(
                        Qt.CheckState.Checked
                    )
                    self.stock_list.setCurrentItem(item)
                    return

            item = QListWidgetItem(symbol)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
            )

            item.setCheckState(Qt.CheckState.Checked)
            self.stock_list.addItem(item)
            self.stock_list.setCurrentItem(item)

            self._refresh_task_count()

        except ValueError as exc:
            self._error(str(exc))

    def _remove_stock(self):
        row = self.stock_list.currentRow()

        if row >= 0:
            self.stock_list.takeItem(row)

        self._refresh_task_count()

    def _selected_symbols(self):
        if self.stock_list.count() == 0:
            return [
                self._normalize_symbol(
                    self.instrument.text()
                )
            ]

        symbols = [
            self.stock_list.item(index).text()
            for index in range(self.stock_list.count())
            if self.stock_list.item(index).checkState()
            == Qt.CheckState.Checked
        ]

        if not symbols:
            raise ValueError("至少須勾選一檔股票。")

        return symbols

    def _capture_strategy_editor(self):
        for key, (fields, modes, ranges) in self._strategy_editors.items():
            self._strategy_cache[key] = {
                name: (modes[name].currentData(), field.text(),
                       [item.text() for item in ranges[name]])
                for name, field in fields.items()
            }
            self._strategy_backend_cache[key] = self._strategy_groups[key][2].currentData()

    def _switch_strategy_editor(self, *_args):
        self._update_strategy_parameters()
        self._refresh_combination_preview()

    def _strategy_specifications(self, key):
        if key not in self._strategy_editors:
            return {p.key: ("fixed", [p.default]) for p in get_strategy_definition(key).parameters}
        fields, modes, ranges = self._strategy_editors[key]
        return {name: (modes[name].currentData(),
                [item.text() for item in ranges[name]] if modes[name].currentData() == "range" else [field.text()])
                for name, field in fields.items()}

    def _selected_strategy_entries(
        self, default_backend
    ):
        entries = []

        for key, check in self._strategy_checks.items():
            if not check.isChecked():
                continue

            definition = get_strategy_definition(key)

            valid, invalid = parameter_combinations(
                key,
                self._strategy_specifications(key),
            )

            if not valid:
                raise ValueError(
                    f"策略「{definition.label}」"
                    "沒有有效參數組合。"
                )

            if any(
                "quantity" in row and (type(row["quantity"]) is not int
                or row["quantity"] <= 0)
                for row in valid
            ):
                raise ValueError(
                    f"策略「{definition.label}」"
                    "交易股數必須為正整數。"
                )

            backend = (
                self._strategy_groups[key][2].currentData()
                if key in self._strategy_groups
                else self._strategy_backend_cache.get(
                    key, "global"
                )
            )

            entries.append({
                "strategy_key": key,
                "parameter_sets": valid,
                "backend": (
                    default_backend
                    if backend == "global"
                    else backend
                ),
                "excluded": len(invalid),
            })

        if not entries:
            raise ValueError("至少須勾選一個策略。")

        return entries

    def _refresh_task_count(self, *_args):
        if not hasattr(self, "task_count_label"):
            return

        try:
            symbols = (
                self._selected_symbols()
                if self.data_source.currentData() == "yfinance"
                else [self.instrument.text()]
            )

            entries = self._selected_strategy_entries(
                "python"
            )

            combinations = sum(
                len(entry["parameter_sets"])
                for entry in entries
            )

            count = len(symbols) * combinations

            if count > DEFAULT_MAX_TASKS:
                raise ValueError("總任務數超出系統上限。")

            excluded = sum(
                entry["excluded"]
                for entry in entries
            )

            self.task_count_label.setText(
                f"股票：{len(symbols)} 檔\n"
                f"策略：{len(entries)} 個\n"
                f"有效參數：{combinations} 組\n"
                f"排除參數：{excluded} 組\n"
                f"總任務：{count:,} 組"
            )

        except (ValueError, TypeError) as exc:
            self.task_count_label.setText(
                f"請完成設定：{exc}"
            )

    def _environment_is_single(self):
        selected = [
            key for key, check
            in self._strategy_checks.items()
            if check.isChecked()
        ]

        return (
            selected == [self.strategy.currentData()]
            and self.strategy_backend.currentData()
            == "global"
            and (
                self.data_source.currentData() != "yfinance"
                or self.stock_list.count() == 0
            )
        )

    def _set_recent_years(self, years):
        if years not in (1, 3, 5, 10):
            raise ValueError("Unsupported date shortcut.")

        today = QDate.currentDate()
        self.filter_dates.setChecked(True)
        self.end_date.setDate(today)
        self.start_date.setDate(today.addYears(-years))

    def _update_strategy_parameters(self) -> None:
        if not self._strategy_editors:
            for key, (panel, form, backend, toggle) in self._strategy_groups.items():
                fields, modes, ranges = {}, {}, {}
                for parameter in get_strategy_definition(key).parameters:
                    row = QWidget()
                    layout = QHBoxLayout(row)
                    layout.setContentsMargins(0, 0, 0, 0)
                    mode = QComboBox()
                    for label, value in (("固定值", "fixed"), ("範圍", "range"), ("指定值", "list")):
                        mode.addItem(label, value)
                    compact(mode, 9)
                    layout.addWidget(mode)
                    field = QLineEdit(parameter.default)
                    compact(field, 10)
                    layout.addWidget(field)
                    range_fields = []
                    for placeholder in ("起始", "結束", "間距"):
                        item = QLineEdit()
                        item.setPlaceholderText(placeholder)
                        compact(item, 7)
                        item.hide()
                        layout.addWidget(item)
                        range_fields.append(item)
                    mode.currentIndexChanged.connect(lambda _, m=mode, f=field, rs=range_fields, k=key: self._edit_strategy_field(k, m, f, rs))
                    for widget in (field, *range_fields):
                        widget.textChanged.connect(lambda _, k=key: self._focus_strategy(k))
                    form.addRow(parameter.label, row)
                    fields[parameter.key], modes[parameter.key], ranges[parameter.key] = field, mode, range_fields
                self._strategy_editors[key] = (fields, modes, ranges)
                backend.currentIndexChanged.connect(self._refresh_task_count)
        key = self.strategy.currentData()
        self._strategy_editor_key = key
        self._strategy_parameter_inputs, self._parameter_modes, self._parameter_ranges = self._strategy_editors[key]
        self.strategy_parameters_panel, self.strategy_parameters_layout, self.strategy_backend, _ = self._strategy_groups[key]
        self.quantity = self._strategy_parameter_inputs.get("quantity")
        self._refresh_combination_preview()

    def _focus_strategy(self, key):
        if getattr(self, "_restoring_strategy_editors", False):
            return
        if self.strategy.currentData() != key:
            self.strategy.setCurrentIndex(self.strategy.findData(key))
        else:
            self._refresh_combination_preview()

    def _edit_strategy_field(self, key, mode, field, ranges):
        self._focus_strategy(key)
        self._parameter_mode_changed(mode, field, ranges)

    def _parameter_mode_changed(self, mode, field, range_fields):
        is_range = mode.currentData() == "range"
        field.setVisible(not is_range)
        if mode.currentData() == "list":
            field.setMaximumWidth(16777215)
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            compact(field, 10)
        for item in range_fields:
            item.setVisible(is_range)
        self._refresh_combination_preview()

    def _read_parameter_combinations(self):
        specifications = {}
        for key, field in self._strategy_parameter_inputs.items():
            mode = self._parameter_modes[key].currentData()
            fields = ([item.text() for item in self._parameter_ranges[key]]
                      if mode == "range" else [field.text()])
            specifications[key] = (mode, fields)
        return parameter_combinations(self.strategy.currentData(), specifications)

    def _refresh_combination_preview(self, *_args):
        try:
            valid, invalid = self._read_parameter_combinations()
            self.combination_summary.setText(
                f"{get_strategy_definition(self.strategy.currentData()).label}：有效組合 {len(valid)} 組，排除 {len(invalid)} 組"
            )
            labels = {parameter.key: parameter.label for parameter in
                      get_strategy_definition(self.strategy.currentData()).parameters}
            self.combination_preview.setPlainText("\n".join(
                "，".join(f"{labels[key]} {value}" for key, value in params.items())
                for params in valid
            ))
            self.preview_toggle.setEnabled(bool(valid))
            if not valid:
                self.preview_toggle.setChecked(False)
            self.invalid_combinations.setPlainText(
                "\n".join("，".join(f"{labels.get(key, key)} {value}"
                    for key, value in params.items()) + f"：{reason}"
                    for params, reason in invalid)
            )
            self.invalid_toggle.setEnabled(bool(invalid))
            if not invalid:
                self.invalid_toggle.setChecked(False)
        except (ValueError, TypeError) as exc:
            self.combination_summary.setText(f"請完成參數設定：{exc}")
            self.combination_preview.clear()
            self.preview_toggle.setEnabled(False)
            self.preview_toggle.setChecked(False)
            self.invalid_combinations.clear()
            self.invalid_toggle.setEnabled(False)
            self.invalid_toggle.setChecked(False)

        self._refresh_task_count()

    def _read_strategy_parameters(self):
        valid, _invalid = self._read_parameter_combinations()
        if len(valid) != 1:
            raise ValueError("請設定單一有效參數組合。")
        return valid[0]

    def _update_source_controls(self) -> None:
        sqlite_mode = self.data_source.currentData() == "sqlite"
        csv_mode = self.data_source.currentData() == "csv"
        download_mode = self.data_source.currentData() == "yfinance"

        self._source_form.setRowVisible(self._database_row, sqlite_mode)
        self._source_form.setRowVisible(self._batch_row, sqlite_mode)
        self._source_form.setRowVisible(self._file_row, csv_mode)
        self.database.setEnabled(sqlite_mode)
        self.batch.setEnabled(sqlite_mode)
        self.refresh_databases.setEnabled(sqlite_mode)
        self.refresh_batches.setEnabled(sqlite_mode)

        self.file_field.setEnabled(csv_mode)
        self.browse.setEnabled(csv_mode)
        self.instrument.setReadOnly(sqlite_mode)
        if download_mode:
            self.filter_dates.setChecked(True)
        self.filter_dates.setEnabled(not download_mode)

        if hasattr(self, "stock_panel"):
            self.stock_panel.setVisible(download_mode)

        self._refresh_task_count()

    def _refresh_databases(self) -> None:
        previous = self.database.currentData()
        self.database.blockSignals(True)
        self.database.clear()

        for path in sorted(DATA_DIRECTORY.glob("*.db")):
            self.database.addItem(path.name, path.name)
            self.database.setItemData(
                self.database.count() - 1, path.name, Qt.ItemDataRole.ToolTipRole
            )

        if previous is not None:
            index = self.database.findData(previous)
            if index >= 0:
                self.database.setCurrentIndex(index)

        self.database.blockSignals(False)
        self._refresh_batches()

    def _refresh_batches(self) -> None:
        self.batch.clear()
        filename = self.database.currentData()

        if not filename:
            return

        try:
            batches = list_batches(filename=filename)
        except (ValueError, FileNotFoundError):
            # Legacy or incompatible databases are not selectable.
            return

        for record in batches.itertuples(index=False):
            label = (
                f"{record.instrument_id} | {record.source} | "
                f"{record.validation_status} | {record.batch_id}"
            )
            self.batch.addItem(
                label,
                (
                    record.instrument_id,
                    record.source,
                    record.batch_id,
                ),
            )
            self.batch.setItemData(
                self.batch.count() - 1, label, Qt.ItemDataRole.ToolTipRole
            )

    def _collect_environment(self, *, validate: bool = True) -> dict:

        specifications = {}

        for key, field in self._strategy_parameter_inputs.items():

            mode = self._parameter_modes[key].currentData()

            fields = (
                [item.text() for item in self._parameter_ranges[key]]
                if mode == "range"
                else [field.text()]
            )

            specifications[key] = {
                "mode": mode,
                "fields": fields,
            }

        parameter_sets = []
        if validate:
            parameter_sets, _ = self._read_parameter_combinations()

        if validate and not parameter_sets:
            raise ValueError("沒有有效的參數組合。")

        source = self.data_source.currentData()

        batch = (
            self.batch.currentData()
            if source == "sqlite"
            else None
        )

        instrument = (
            batch[0]
            if batch
            else self.instrument.text().strip()
        )

        policy, _ = self.settings.market_policy_context(
            override=self._environment_missing_data_policy
        )

        return {
            "source_mode": source,
            "csv_filename": (
                str(Path(self.file_field.text().strip()).resolve())
                if source == "csv" and self.file_field.text().strip()
                else ""
            ),
            "database_filename": (
                self.database.currentData()
                if source == "sqlite"
                else ""
            ),
            "batch_selection": list(batch) if batch else None,
            "instrument": instrument,
            "strategy_key": self.strategy.currentData(),
            "parameter_specifications": specifications,
            "parameter_sets": parameter_sets,
            "initial_cash": self.initial_cash.text().strip(),
            "commission_rate": self.commission.text().strip(),
            "sell_tax_rate": self.sell_tax.text().strip(),
            "filter_dates": self.filter_dates.isChecked(),
            "start_date": self.start_date.date().toString("yyyy-MM-dd"),
            "end_date": self.end_date.date().toString("yyyy-MM-dd"),
            "missing_data_policy": policy,
            "position_management": self._position_management(),
            "benchmark": self._benchmark_config(),
        }


    def _collect_environment_v2(self):
        source = self.data_source.currentData()

        params = self._collect_environment(validate=False)

        if source == "yfinance":
            instruments = self._selected_symbols()
        else:
            instruments = [params["instrument"]]

        entries = []

        for key, check in self._strategy_checks.items():
            if not check.isChecked():
                continue

            specifications = self._strategy_specifications(key)

            valid, invalid = parameter_combinations(
                key, specifications
            )

            if not valid:
                raise ValueError(f"策略 {key} 無有效參數。")

            if any(
                "quantity" in row and (type(row["quantity"]) is not int
                or row["quantity"] <= 0)
                for row in valid
            ):
                raise ValueError("交易股數必須為正整數。")

            backend = self._strategy_groups[key][2].currentData()

            entries.append({
                "strategy_key": key,
                "backend": backend,
                "parameter_specifications": {
                    name: {
                        "mode": mode,
                        "fields": [str(x) for x in fields],
                    }
                    for name, (mode, fields)
                    in specifications.items()
                },
                "parameter_sets": valid,
            })

        if not entries:
            raise ValueError("至少須勾選一個策略。")

        total = len(instruments) * sum(
            len(entry["parameter_sets"])
            for entry in entries
        )

        if total > DEFAULT_MAX_TASKS:
            raise ValueError("單一環境檔任務數超出上限。")

        first = entries[0]

        params.update({
            "instrument": instruments[0],
            "instruments": instruments,
            "strategies": entries,
            "strategy_key": first["strategy_key"],
            "parameter_specifications":
                first["parameter_specifications"],
            "parameter_sets": first["parameter_sets"],
        })

        return params


    def _open_environment_manager(self):
        if self._worker is not None or self.task_queue.active: return
        from frontend.components.environment_manager import EnvironmentManager
        EnvironmentManager(self).exec()

    def _open_time_split(self):
        if self._worker is not None or self.task_queue.active: return
        try:
            win=self.window(); page=win.advanced_analysis_page
            page._set_env(self._collect_environment_v2(),'目前回測設定')
            page.chart_tabs.setCurrentIndex(1)
            win.nav.setCurrentRow(win._navigation_pages.index(win.advanced_analysis_index))
        except Exception as exc: self._error(str(exc))

    def restore_result_environment(self):
        if self._worker is not None or self.task_queue.active: return
        try:
            if not self._saved_rows or self._selected_result_index is None:
                raise ValueError('請先選擇已匯入的回測組合。')
            row=self._saved_rows[self._selected_result_index]; source=Path(row['_source_file']); db=source if source.suffix.lower()=='.duckdb' else source.with_name('results.duckdb')
            if not db.is_file(): raise ValueError('缺少 DuckDB 環境資料。')
            from backend.research.batch_duckdb import read_metadata
            from backend.backtest.backtest_environment import create_environment
            env=read_metadata(db)['environment']; env=create_environment(env)['parameters']
            if QMessageBox.question(self,'還原回測環境','以歷史 ENV 取代目前回測設定？運算模式與 Workers 仍使用全域設定。',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            self._load_environment_parameters(env)
            win=self.window(); win.nav.setCurrentRow(win._navigation_pages.index(3))
        except Exception as exc: self._error(str(exc))

    def _export_environment(self) -> None:

        if self._worker is not None:
            return

        try:
            parameters = self._collect_environment_v2()

            directory = self.settings.output_directory(
                "environments"
            )

            filename, _ = QFileDialog.getSaveFileName(
                self,
                "匯出回測環境檔",
                str(directory / "backtest_environment.json"),
                "JSON Files (*.json)",
            )

            if not filename:
                return

            path = Path(filename).with_suffix(".json")

            if path == self.settings.global_path:
                raise ValueError("不得覆寫全域設定檔。")

            if path.resolve() == self.settings.global_path.resolve():
                raise ValueError("不得覆寫全域設定檔。")

            selected = self.settings.load_global().get(
                "environment_file", ""
            )

            if selected and path.resolve() == self.settings.resolve_path(selected):
                raise ValueError("不得覆寫應用程式環境設定檔。")

            if path.exists():

                answer = QMessageBox.question(
                    self,
                    "確認覆寫",
                    f"是否覆寫環境檔？\n{path}",
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

            path = save_environment(path, parameters)

            self.status_label.setText(
                f"環境檔已匯出：{path}"
            )

        except Exception as exc:
            self._error(str(exc))

    def _import_environment(self) -> None:
        if self._worker is not None:
            return

        try:
            directory = self.settings.output_directory(
                "environments"
            )

            filenames, _ = QFileDialog.getOpenFileNames(
                self,
                "匯入回測環境檔",
                str(directory),
                "JSON Files (*.json)",
            )

            if not filenames:
                return
            if len(filenames) > 1:
                self.task_queue.add_paths(filenames)
                self.status_label.setText("已加入批次任務")
                return
            filename = filenames[0]
            self._load_environment_file(filename)

            self.status_label.setText(
                f"環境檔已匯入：{filename}"
            )

        except Exception as exc:
            self._error(str(exc))

    def _load_environment_file(self, filename):
        if self._worker is not None:
            raise RuntimeError("回測執行中。")

        self._load_environment_parameters(load_environment(filename))

    def _load_environment_parameters(self, params):
        if self._worker is not None:
            raise RuntimeError("回測執行中。")
        instruments = params.get(
            "instruments", [params["instrument"]]
        )

        strategies = params.get("strategies") or [{
            "strategy_key": params["strategy_key"],
            "backend": "global",
            "parameter_specifications":
                params["parameter_specifications"],
            "parameter_sets": params["parameter_sets"],
        }]

        total = len(instruments) * sum(
            len(entry["parameter_sets"])
            for entry in strategies
        )

        if total > DEFAULT_MAX_TASKS:
            raise ValueError("單一環境檔任務數超出上限。")

        if params["source_mode"] == "yfinance":
            instruments = [
                self._normalize_symbol(value)
                for value in instruments
            ]

            if len(set(instruments)) != len(instruments):
                raise ValueError("股票清單包含重複標的。")

        for entry in strategies:
            legacy = dict(params)
            legacy.update(entry)
            legacy["instrument"] = instruments[0]

            self._validate_environment_inputs(legacy)

            if self.strategy_backend.findData(
                entry["backend"]
            ) < 0:
                raise ValueError("策略後端不存在。")

        snapshot = self._snapshot_environment_ui()

        try:
            self._restore_environment_v2(
                params, instruments, strategies
            )
        except Exception:
            self._restore_environment_ui_snapshot(snapshot)
            raise

    def _snapshot_environment_ui(self):
        from copy import deepcopy

        self._capture_strategy_editor()

        return {
            "parameters":
                self._collect_environment(validate=False),
            "stocks": [
                (
                    self.stock_list.item(i).text(),
                    self.stock_list.item(i).checkState(),
                )
                for i in range(self.stock_list.count())
            ],
            "checks": {
                key: check.isChecked()
                for key, check in self._strategy_checks.items()
            },
            "cache": deepcopy(self._strategy_cache),
            "backends":
                deepcopy(self._strategy_backend_cache),
            "editor": self._strategy_editor_key,
            "policy": self._environment_missing_data_policy,
            "position_management": self._environment_position_management,
            "benchmark": self._environment_benchmark,
        }

    def _restore_environment_ui_snapshot(self, snapshot):
        params = snapshot["parameters"]

        self._apply_environment_blocked(
            params, restoring=True
        )

        self._strategy_cache = snapshot["cache"]
        self._strategy_backend_cache = snapshot["backends"]
        self._strategy_editor_key = snapshot["editor"]

        self._restore_cached_editor()

        self.stock_list.clear()

        for symbol, state in snapshot["stocks"]:
            item = QListWidgetItem(symbol)
            item.setFlags(
                item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(state)
            self.stock_list.addItem(item)

        for key, checked in snapshot["checks"].items():
            self._strategy_checks[key].setChecked(checked)

        self._environment_missing_data_policy = snapshot["policy"]
        self._environment_position_management = snapshot.get("position_management")
        self._environment_benchmark = snapshot.get("benchmark")
        self._refresh_position_management_label()
        self._refresh_combination_preview()
        self._refresh_task_count()

    def _apply_environment_blocked(
        self, params, restoring=False
    ):
        controls = [
            self.data_source,
            self.database,
            self.batch,
            self.strategy,
            self.filter_dates,
            self.strategy_backend,
        ]

        states = [
            control.blockSignals(True)
            for control in controls
        ]

        try:
            self._apply_environment(
                params, restoring=restoring
            )
        finally:
            for control, state in zip(controls, states):
                control.blockSignals(state)

    def _restore_cached_editor(self):
        self._restoring_strategy_editors = True
        try:
            for key, (fields, modes, ranges) in self._strategy_editors.items():
                defaults = {p.key: p.default for p in get_strategy_definition(key).parameters}
                saved = self._strategy_cache.get(key, {})
                for name, field in fields.items():
                    mode, value, values = saved.get(name, ("fixed", defaults[name], ["", "", ""]))
                    widgets = [modes[name], field, *ranges[name]]
                    blocked = [w.blockSignals(True) for w in widgets]
                    try:
                        modes[name].setCurrentIndex(modes[name].findData(mode))
                        field.setText(str(value))
                        for w, v in zip(ranges[name], values):
                            w.setText(str(v))
                        field.setVisible(mode != "range")
                        for w in ranges[name]:
                            w.setVisible(mode == "range")
                    finally:
                        for w, state in zip(widgets, blocked):
                            w.blockSignals(state)
                backend = self._strategy_groups[key][2]
                backend.setCurrentIndex(backend.findData(self._strategy_backend_cache.get(key, "global")))
            self._update_strategy_parameters()
        finally:
            self._restoring_strategy_editors = False

    def _restore_environment_v2(
        self, params, instruments, strategies
    ):
        first = strategies[0]
        legacy = dict(params)
        legacy.update(first)
        legacy["instrument"] = instruments[0]

        self._apply_environment_blocked(legacy)

        self._strategy_cache.clear()
        self._strategy_backend_cache.clear()

        for entry in strategies:
            key = entry["strategy_key"]

            defaults = {
                parameter.key: str(parameter.default)
                for parameter
                in get_strategy_definition(key).parameters
            }

            cache = {}

            for name, specification in (
                entry["parameter_specifications"].items()
            ):
                mode = specification["mode"]
                fields = specification["fields"]

                cache[name] = (
                    mode,
                    defaults[name]
                        if mode == "range" else fields[0],
                    list(fields)
                        if mode == "range" else ["", "", ""],
                )

            self._strategy_cache[key] = cache

            self._strategy_backend_cache[key] = (
                entry["backend"]
            )

        self._strategy_editor_key = first["strategy_key"]
        self._restore_cached_editor()

        selected = {
            entry["strategy_key"]
            for entry in strategies
        }

        for key, check in self._strategy_checks.items():
            check.setChecked(key in selected)
            panel, _, _, toggle = self._strategy_groups[key]
            previous = toggle.blockSignals(True)
            toggle.setChecked(key in selected)
            panel.setVisible(key in selected)
            toggle.blockSignals(previous)

        old = self.stock_list.blockSignals(True)

        try:
            self.stock_list.clear()

            if params["source_mode"] == "yfinance":
                for symbol in instruments:
                    item = QListWidgetItem(symbol)
                    item.setFlags(
                        item.flags()
                        | Qt.ItemFlag.ItemIsUserCheckable
                    )
                    item.setCheckState(Qt.CheckState.Checked)
                    self.stock_list.addItem(item)
        finally:
            self.stock_list.blockSignals(old)

        self._refresh_combination_preview()
        self._refresh_task_count()

    def _validate_environment_inputs(self, params: dict) -> None:

        required_strings = (
            "source_mode", "strategy_key", "csv_filename",
            "database_filename", "instrument", "initial_cash", "commission_rate",
            "sell_tax_rate", "start_date", "end_date", "missing_data_policy",
        )
        if not isinstance(params, dict) or any(
            not isinstance(params.get(key), str) for key in required_strings
        ):
            raise ValueError("環境檔缺少必要文字欄位，或欄位型別不正確。")
        if type(params.get("filter_dates")) is not bool:
            raise ValueError("日期篩選設定必須為布林值。")
        if params["missing_data_policy"] not in (
            "strict", "skip_annotated", "retry_then_skip_annotated", "ask_each_time"
        ):
            raise ValueError("不支援的資料缺漏政策。")
        for key in ("initial_cash", "commission_rate", "sell_tax_rate"):
            try:
                value = Decimal(params[key])
            except InvalidOperation as exc:
                raise ValueError(f"{key} 必須為有效數值。") from exc
            if not value.is_finite() or value < 0:
                raise ValueError(f"{key} 必須為非負有限數值。")
        if not params["instrument"].strip():
            raise ValueError("股票代碼不得為空。")
        if params["source_mode"] == "yfinance":
            symbol = params["instrument"].upper()
            if not symbol.endswith(".TW") or not symbol[:-3].isdigit():
                raise ValueError("請輸入 TWSE 股票代碼，例如 2330.TW。")
            if not params["filter_dates"]:
                raise ValueError("yfinance 必須啟用日期篩選。")
        if params["filter_dates"] and params["start_date"] > params["end_date"]:
            raise ValueError("回測開始日期不得晚於結束日期。")
        if not isinstance(params.get("parameter_specifications"), dict):
            raise ValueError("策略參數定義必須為物件。")
        if not isinstance(params.get("parameter_sets"), list) or not all(
            isinstance(row, dict) for row in params["parameter_sets"]
        ):
            raise ValueError("參數組合格式不正確。")
        for item in params["parameter_specifications"].values():
            if not isinstance(item, dict) or item.get("mode") not in ("fixed", "list", "range"):
                raise ValueError("策略參數輸入模式不正確。")
            fields = item.get("fields")
            if (
                not isinstance(fields, list)
                or len(fields) != (3 if item["mode"] == "range" else 1)
                or not all(isinstance(value, str) for value in fields)
            ):
                raise ValueError("策略參數輸入欄位不正確。")

        source = params["source_mode"]
        strategy = params["strategy_key"]

        if self.data_source.findData(source) < 0:
            raise ValueError("資料來源不存在。")

        if self.strategy.findData(strategy) < 0:
            raise ValueError("策略不存在。")

        definition = get_strategy_definition(strategy)

        specifications = params["parameter_specifications"]

        expected = {
            parameter.key
            for parameter in definition.parameters
        }

        if set(specifications) != expected:
            raise ValueError("策略參數定義不相容。")

        valid, _ = parameter_combinations(
            strategy,
            {
                key: (item["mode"], item["fields"])
                for key, item in specifications.items()
            },
        )

        if not valid:
            raise ValueError("沒有有效的參數組合。")

        def normalize(rows):
            return [
                {
                    key: str(value)
                    for key, value in row.items()
                }
                for row in rows
            ]

        if normalize(valid) != normalize(params["parameter_sets"]):
            raise ValueError("環境檔參數組合與目前策略定義不一致。")

        for row in valid:
            quantity = row.get("quantity")

            if quantity is not None and (type(quantity) is not int or quantity <= 0):
                raise ValueError("交易股數必須為正整數。")

        for field, key in (
            (self.start_date, "start_date"),
            (self.end_date, "end_date"),
        ):
            value = QDate.fromString(
                params[key], "yyyy-MM-dd"
            )

            if (
                not value.isValid()
                or value < field.minimumDate()
                or value > field.maximumDate()
            ):
                raise ValueError(f"{key} 超出日期範圍。")

        if source == "csv":

            if not Path(params["csv_filename"]).is_file():
                raise ValueError("指定 CSV 檔案不存在。")

        elif source == "sqlite":

            name = params["database_filename"]
            selection = params.get("batch_selection")
            if (
                not isinstance(selection, (list, tuple))
                or len(selection) != 3
                or not all(isinstance(value, str) for value in selection)
                or selection[0] != params["instrument"]
            ):
                raise ValueError("行情批次資訊不完整，或股票代碼不一致。")

            if not any(
                path.name == name
                for path in DATA_DIRECTORY.glob("*.db")
            ):
                raise ValueError("指定資料庫不存在。")

            batches = list_batches(filename=name)

            target = tuple(params["batch_selection"])

            available = any(
                (
                    record.instrument_id,
                    record.source,
                    record.batch_id,
                ) == target
                for record in batches.itertuples(index=False)
            )

            if not available:
                raise ValueError("指定行情批次不存在。")

    def _apply_environment(self, params: dict, *, restoring: bool = False) -> None:

        source = params["source_mode"]

        self.data_source.setCurrentIndex(
            self.data_source.findData(source)
        )

        if source == "sqlite":

            self._refresh_databases()

            self.database.setCurrentIndex(
                self.database.findData(
                    params["database_filename"]
                )
            )

            self._refresh_batches()

            target = tuple(params["batch_selection"] or ())

            index = next(
                (
                    i for i in range(self.batch.count())
                    if self.batch.itemData(i) is not None
                    and tuple(self.batch.itemData(i)) == target
                ),
                -1,
            )

            if index < 0 and not restoring:
                raise ValueError("無法還原指定行情批次。")

            self.batch.setCurrentIndex(index)

        self.file_field.setText(params["csv_filename"])
        self.instrument.setText(params["instrument"])

        self.strategy.setCurrentIndex(
            self.strategy.findData(params["strategy_key"])
        )

        self._update_strategy_parameters()

        for key, specification in (
            params["parameter_specifications"].items()
        ):

            mode = self._parameter_modes[key]
            field = self._strategy_parameter_inputs[key]
            ranges = self._parameter_ranges[key]

            widgets = [mode, field, *ranges]

            previous = [
                widget.blockSignals(True)
                for widget in widgets
            ]

            try:
                mode.setCurrentIndex(
                    mode.findData(specification["mode"])
                )

                is_range = specification["mode"] == "range"

                if is_range:

                    for widget, value in zip(
                        ranges, specification["fields"]
                    ):
                        widget.setText(value)

                else:
                    field.setText(
                        specification["fields"][0]
                    )

                field.setVisible(not is_range)
                if specification["mode"] == "list":
                    field.setMaximumWidth(16777215)
                    field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                else:
                    compact(field, 10)

                for widget in ranges:
                    widget.setVisible(is_range)

            finally:

                for widget, state in zip(widgets, previous):
                    widget.blockSignals(state)

        self.initial_cash.setText(params["initial_cash"])
        self.commission.setText(params["commission_rate"])
        self.sell_tax.setText(params["sell_tax_rate"])

        self.start_date.setDate(
            QDate.fromString(
                params["start_date"], "yyyy-MM-dd"
            )
        )

        self.end_date.setDate(
            QDate.fromString(
                params["end_date"], "yyyy-MM-dd"
            )
        )

        self.filter_dates.setChecked(params["filter_dates"])

        self._environment_missing_data_policy = (
            params["missing_data_policy"]
        )
        self._environment_position_management = params.get("position_management")
        self._environment_benchmark = params.get("benchmark")
        self._refresh_position_management_label()

        self._update_source_controls()
        self.start_date.setEnabled(self.filter_dates.isChecked())
        self.end_date.setEnabled(self.filter_dates.isChecked())
        self._refresh_combination_preview()

    def _choose_file(self) -> None:
        try:
            folder = self.settings.output_directory("imports")
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "選擇行情 CSV",
                str(folder),
                "CSV Files (*.csv);;All Files (*)",
            )
            if filename:
                self.file_field.setText(filename)
        except Exception as exc:
            self._error(str(exc))

    def _update_computing_display(self, computing: dict) -> tuple[ExecutionMode, int]:
        mode = ExecutionMode(computing["execution_mode"])
        workers = (
            1 if mode == ExecutionMode.SEQUENTIAL
            else computing["max_workers"]
        )
        mode_text = {
            ExecutionMode.SEQUENTIAL: "序列",
            ExecutionMode.MULTITHREADING: "多執行緒",
            ExecutionMode.MULTIPROCESSING: "多進程",
        }[mode]
        result_text = {
            "summary": "績效摘要",
            "full": "完整結果",
        }[computing["result_mode"]]
        self.computing_mode_label.setText(
            f"{computing['backend']} / {mode_text} / {result_text}"
        )
        self.computing_workers_label.setText(str(workers))
        return mode, workers

    def _execute(self) -> None:
        if self._worker is not None:
            return

        source_mode = self.data_source.currentData()
        filename = self.file_field.text().strip()
        instrument = self.instrument.text().strip()
        database_filename = ""
        batch_selection = None
        download_symbol = ""

        if source_mode == "sqlite":
            database_filename = self.database.currentData()
            batch_selection = self.batch.currentData()

            if not database_filename or batch_selection is None:
                self._error("請先選擇 SQLite 資料庫及行情批次。")
                return

            if len(batch_selection) != 3:
                self._error("SQLite 行情批次資訊不完整。")
                return

            instrument = batch_selection[0]
            self.instrument.setText(instrument)

        elif source_mode == "yfinance":
            try:
                download_symbol = self._selected_symbols()[0]
            except ValueError as exc:
                self._error(str(exc))
                return

            instrument = "TWSE:" + download_symbol[:-3]

        elif source_mode == "csv":
            if not Path(filename).is_file():
                self._error("請先選擇有效的本機行情檔案。")
                return

            if not instrument:
                self._error("股票代碼不得為空。")
                return

        else:
            self._error("不支援的行情資料來源。")
            return

        try:
            computing = self.settings.load_global()["computing"]

            entries = self._selected_strategy_entries(
                computing["backend"]
            )

            if self._queue_owner is not None:
                entries = self._queue_owner.study_entries(entries)

            instruments = (
                [
                    "TWSE:" + symbol[:-3]
                    for symbol in self._selected_symbols()
                ]
                if source_mode == "yfinance"
                else [instrument]
            )

            total_tasks = len(instruments) * sum(
                len(entry["parameter_sets"])
                for entry in entries
            )

            if total_tasks > DEFAULT_MAX_TASKS:
                raise ValueError("總任務數超出系統上限。")

            first_entry = entries[0]
            strategy_key = first_entry["strategy_key"]
            strategy_label = get_strategy_definition(
                strategy_key
            ).label

            parameter_sets = first_entry["parameter_sets"]
            strategy_parameters = parameter_sets[0]

            quantity = strategy_parameters.get(
                "quantity"
            )

            if quantity is not None and (type(quantity) is not int or quantity <= 0):
                raise ValueError(
                    "目前策略必須提供正整數交易股數。"
                )

            start = self.start_date.date().toPython()
            end = self.end_date.date().toPython()

            effective = self.settings.effective()
            missing_data_policy, policy_source = self.settings.market_policy_context(
                effective, override=self._environment_missing_data_policy
            )
            confirmation = MarketMissingConfirmation(self)

            print(f"[DEBUG][Computing] BacktestPage computing={computing!r}", flush=True)
            execution_mode, max_workers = self._update_computing_display(computing)

            worker = BacktestWorker(
                filename=filename,
                instrument=instrument,
                strategy_mode=strategy_key,
                quantity=quantity,
                initial_cash=self.initial_cash.text().strip(),
                commission=self.commission.text().strip(),
                sell_tax=self.sell_tax.text().strip(),
                filter_dates=self.filter_dates.isChecked(),
                start=start,
                end=end,
                parent=self,
                source_mode=source_mode,
                database_filename=database_filename,
                batch_selection=batch_selection,
                delay_seconds=0,
                download_symbol=download_symbol,
                missing_data_policy=missing_data_policy,
                policy_source=policy_source, confirm_missing=confirmation.confirm,
                error_policy=effective["task_queue"]["error_policy"],
                strategy_parameters=strategy_parameters,
                parameter_sets=parameter_sets if len(parameter_sets) > 1 else None,
                execution_mode=execution_mode,
                max_workers=max_workers,
                backend=computing["backend"],
                batch_size=computing["batch_size"],
                result_mode=computing["result_mode"],
                instruments=instruments,
                strategy_entries=entries,
                position_management=self._position_management(),
                benchmark=self._benchmark_config(),
                cache_settings=effective,
            )

            self._report_parameters = {
                "backend": computing["backend"],
                "execution_mode": execution_mode.value,
                "max_workers": max_workers,
                "batch_size": computing["batch_size"],
                "result_mode": computing["result_mode"],
                "source_mode": source_mode,
                "csv_filename": filename if source_mode == "csv" else "",
                "database_filename": database_filename,
                "batch_selection": list(batch_selection)
                if batch_selection is not None else None,
                "instrument_id": instrument,
                "download_symbol": download_symbol,
                "missing_data_policy": missing_data_policy,
                "policy_source": policy_source,
                "strategy": strategy_label,
                "strategy_mode": strategy_key,
                "total_tasks": total_tasks,
                "quantity": quantity,
                "position_management": self._position_management(),
                "benchmark": self._benchmark_config(),
                "strategy_parameters": {
                    key: str(value)
                    for key, value
                    in strategy_parameters.items()
                },
                "initial_cash": self.initial_cash.text().strip(),
                "commission_rate": self.commission.text().strip(),
                "sell_tax_rate": self.sell_tax.text().strip(),
                "filter_dates": self.filter_dates.isChecked(),
                "start_date": start.isoformat()
                if self.filter_dates.isChecked() else None,
                "end_date": end.isoformat()
                if self.filter_dates.isChecked() else None,
                "delay_seconds": 0
                if source_mode in ("sqlite", "yfinance") else None,
            }

            self._market_frames = {}
            self._benchmark_frame = None
            self._benchmark_metrics = {}
            self.benchmark_summary.setText("正在計算個股買進持有基準……")
            self.performance_charts.set_result(None, None, None, None)
            self._audits_by_instrument = {}
            self._batch_task_records = []

            self._backend_task_counts = {}
            for entry in entries:
                backend = entry["backend"]
                self._backend_task_counts[backend] = (
                    self._backend_task_counts.get(
                        backend, 0
                    )
                    + len(instruments)
                    * len(entry["parameter_sets"])
                )

            self._configured_execution_mode = execution_mode
            self._configured_max_workers = max_workers

            self.result = None
            self.indicator_chart.set_data(None)
            self._saved_rows = []
            self._export_run_id = uuid.uuid4().hex
            self.selected_result_label.setText("目前顯示：正在執行新回測")
            self._batch_results = []
            self._selected_result_index = None
            self.batch_table.setRowCount(0)
            self.batch_table.setColumnCount(0)
            self._audit_info = {}
            self._market_frame = None
            for label in self.metric_values.values():
                label.setText("不適用")
                color_label(label, None)
            self.summary.setText(
                "正在執行新回測；尚無本次結果。"
            )
            self.data_quality_summary.setText(
                "正在取得行情資料品質紀錄……"
            )
            self.audit_raw.clear()
            self.audit_toggle.setChecked(False)

            for table in (self.fills_table, self.equity_table, self.rejections_table):
                table.setRowCount(0)
            self.equity_chart.clear_chart()
            self.market_chart.clear_chart()
            self.performance_summary.setText("正在計算績效……")
            self.export_fills.setEnabled(False)
            self.export_equity.setEnabled(False)
            self.export_report.setEnabled(False)
            self.run_button.setEnabled(False)
            self.status_label.setText("正在執行回測……")
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("0.0%")
            self.eta_label.setText(
                "已執行時間：00:00:00　預估剩餘時間：計算中"
            )
            self._started_at = monotonic()

            self._research_environment = (
                self._collect_environment_v2()
            )
            if self._queue_owner is not None:
                study = self._queue_owner.study_metadata()
                if study is not None:
                    self._research_environment["research_study"] = study
            self._research_computing = dict(computing)
            self._research_records = []
            self.export_batch_button.setEnabled(False)

            worker.research_queue_mode = (
                self._queue_owner is not None
            )

            self._worker = worker
            worker.finished.connect(confirmation.deleteLater)
            worker.progress.connect(self._update_progress)
            worker.audit.connect(self._record_audit)
            worker.market_data.connect(self._record_market_data)
            worker.phase.connect(self.status_label.setText)
            worker.succeeded.connect(self._completed)
            worker.batch_succeeded.connect(self._batch_completed)
            worker.failed.connect(self._failed)
            worker.finished.connect(self._finished)
            worker.start()

        except Exception as exc:
            self._error(str(exc))

    @staticmethod
    def _fills_frame(result: Any) -> pd.DataFrame:
        return pd.DataFrame([
            {
                "order_id": fill.order_id,
                "instrument_id": fill.instrument_id,
                "action": fill.action.value,
                "quantity": str(fill.quantity),
                "price": str(fill.price),
                "fee": str(fill.fee),
                "tax": str(fill.tax),
                "filled_at": fill.filled_at.isoformat(),
            }
            for fill in result.fills
        ], columns=[
            "order_id", "instrument_id", "action",
            "quantity", "price", "fee", "tax", "filled_at",
        ])

    def _show_table(self, table: QTableWidget, frame: pd.DataFrame) -> None:
        names = {"order_id": "訂單編號", "instrument_id": "股票代碼",
                 "action": "買賣方向", "quantity": "交易股數", "price": "成交價格",
                 "fee": "手續費", "tax": "交易稅", "filled_at": "成交時間",
                 "as_of": "估值時間", "cash": "現金餘額", "equity": "總資產",
                 "reason": "拒絕原因"}
        numeric = {"quantity", "price", "fee", "tax", "cash", "equity"}
        table.clear()
        table.setColumnCount(len(frame.columns))
        table.setHorizontalHeaderLabels([display_name(c,self._display_language(),names) for c in frame.columns])
        table.setRowCount(len(frame))
        for row_number, row in enumerate(frame.itertuples(index=False, name=None)):
            for column_number, value in enumerate(row):
                key = frame.columns[column_number]
                text = {"buy": "買進", "sell": "賣出"}.get(str(value).lower(), str(value)) if key == "action" else str(value)
                if key in numeric:
                    try: text=str(int(value)) if key=="quantity" else f"{float(value):.{self._display_digits()}f}"
                    except (ValueError,TypeError): pass
                item = make_item(value, text, numeric=key in numeric)
                if key == "action":
                    color_item(item, 1 if str(value).lower() == "buy" else -1 if str(value).lower() == "sell" else 0)
                table.setItem(row_number, column_number, item)
        table.resizeColumnsToContents()
        table.capture_order()

    def _update_progress(
        self,
        completed: int,
        total: int,
    ) -> None:
        if total <= 0:
            return

        completed = max(0, min(completed, total))
        if self._queue_owner is not None:
            self._queue_owner.on_progress(completed, total)

        fraction = completed / total

        self.progress_bar.setValue(
            round(fraction * 1000)
        )
        self.progress_bar.setFormat(
            f"{fraction * 100:.1f}%"
        )

        elapsed = (
            max(0.0, monotonic() - self._started_at)
            if self._started_at is not None
            else 0.0
        )

        elapsed_text = str(
            timedelta(seconds=int(elapsed))
        )

        if completed == total:
            eta_text = "00:00:00"
        elif completed == 0 or elapsed < 0.5:
            eta_text = "計算中"
        else:
            remaining = (
                elapsed * (total - completed) / completed
            )
            eta_text = str(
                timedelta(seconds=round(remaining))
            )

        self.eta_label.setText(
            f"已執行時間：{elapsed_text}　"
            f"預估剩餘時間：{eta_text}"
        )

    def _record_audit(self, details):
        if isinstance(details, dict) and "by_instrument" in details:
            self._audits_by_instrument = details["by_instrument"]
            self._audit_info = {}
        else:
            self._audit_info = (
                dict(details)
                if isinstance(details, dict)
                else {}
            )

    def _record_market_data(self, frame):
        if isinstance(frame, dict):
            self._market_frames = frame
            self._benchmark_frame = None
            self._benchmark_metrics = {}
            self._market_frame = None
        else:
            self._market_frame = (
                frame if isinstance(frame, pd.DataFrame)
                else None
            )

    def _select_record_context(self, record):
        instrument = record.instrument
        strategy_key = record.strategy_key
        settings = record.task.settings

        report = self._report_parameters

        report["instrument_id"] = instrument
        report["strategy_mode"] = strategy_key
        report["strategy"] = get_strategy_definition(
            strategy_key
        ).label

        report["download_symbol"] = (
            instrument.removeprefix("TWSE:") + ".TW"
            if report.get("source_mode") == "yfinance"
            else ""
        )

        report["task_id"] = record.task_id
        report["backend"] = settings["backend"]

        count = getattr(
            self, "_backend_task_counts", {}
        ).get(settings["backend"], 1)

        mode = (
            ExecutionMode.SEQUENTIAL
            if count == 1
            else self._configured_execution_mode
        )

        report["execution_mode"] = mode.value
        report["max_workers"] = (
            1 if mode == ExecutionMode.SEQUENTIAL
            else self._configured_max_workers
        )

        report["strategy_parameters"] = {
            key: str(value)
            for key, value in record.parameters.items()
        }

        report["quantity"] = record.parameters.get("quantity")

        self._audit_info = getattr(
            self, "_audits_by_instrument", {}
        ).get(instrument, {})

        self._market_frame = getattr(
            self, "_market_frames", {}
        ).get(instrument)

    def _batch_completed(self, results: object) -> None:
        if self._queue_owner is not None:
            self._save_queued_research_result(results)
            return

        self._research_records = list(results)
        self.export_batch_button.setEnabled(
            bool(self._research_records)
            and all(
                hasattr(record, "task_id")
                for record in self._research_records
            )
        )

        try:
            presentation_started = monotonic()
            self._batch_task_records = list(results)
            self._batch_results = [
                item.legacy_row()
                if hasattr(item, "legacy_row")
                else item
                for item in self._batch_task_records
            ]
            identified = all(
                hasattr(record, "task_id")
                for record in self._batch_task_records
            )

            keys = list(dict.fromkeys(key for params, _, _ in self._batch_results for key in params))

            if identified:
                identity_headers = [
                    "組合編號", "股票代碼",
                    "策略", "運算後端",
                ] + [self._parameter_label(key, language="zh") for key in keys]
            else:
                labels = {
                    p.key: p.label
                    for p in get_strategy_definition(
                        self._report_parameters["strategy_mode"]
                    ).parameters
                }

                identity_headers = (
                    ["組合編號"]
                    + [labels[key] for key in keys]
                )

            headers = identity_headers + [
                "總報酬率", "最大回撤", "年化複合報酬率", "夏普比率", "交易次數", "勝率", "平均交易報酬", "獲利因子",
                "年度平均交易次數", "年度交易次數中位數", "狀態"
            ]
            table = self.batch_table
            table.setSortingEnabled(False)
            table.setColumnCount(len(headers))
            table.setHorizontalHeaderLabels([display_name(k,self._display_language(),{k:h}) for k,h in zip((["task_id","instrument","strategy","backend"]+keys if identified else ["task_id"]+keys)+["total_return_pct","max_drawdown_pct","cagr_pct","sharpe","completed_trades","win_rate","average_trade_return_pct","profit_factor","annual_trade_count_mean","annual_trade_count_median","status"],headers)])
            table.setRowCount(len(self._batch_results))
            first_success = None
            from frontend.components.result_format import format_metric
            digits = self._display_digits()
            for row, (parameters, result, error) in enumerate(self._batch_results):
                row_audit = self._audit_info

                if identified:
                    record = self._batch_task_records[row]

                    definition = get_strategy_definition(
                        record.strategy_key
                    )

                    labels = {
                        p.key: p.label
                        for p in definition.parameters
                    }

                    values = [
                        row + 1,
                        record.instrument,
                        definition.label,
                        record.task.settings["backend"],
                    ] + [parameters.get(key) for key in keys]

                    row_audit = getattr(
                        self, "_audits_by_instrument", {}
                    ).get(record.instrument, {})

                else:
                    values = [row + 1] + [
                        parameters.get(key) for key in keys
                    ]

                if error is None:
                    if first_success is None:
                        first_success = row
                    if isinstance(
                        result, (BacktestSummary, NumericalFullResult)
                    ):
                        performance = result.performance
                        advanced = performance
                    else:
                        performance = analyze_equity(
                            result.equity_curve,
                            self._report_parameters["initial_cash"],
                        )
                        advanced = analyze_advanced(
                            result.equity_curve, result.fills
                        )
                    sharpe = advanced["sharpe"]
                    values += [performance["total_return_pct"], performance["max_drawdown_pct"],
                               None if advanced["cagr"] is None else advanced["cagr"] * 100,
                               sharpe, advanced["completed_trades"], advanced.get("win_rate"),
                               advanced.get("average_trade_return_pct"), advanced.get("profit_factor"),
                               advanced.get("annual_trade_count_mean"), advanced.get("annual_trade_count_median"), "完成"]
                else:
                    values += [None] * (len(headers) - len(values) - 1) + [error]
                for column, value in enumerate(values):
                    text = "不適用" if value is None else str(value)
                    if column >= len(identity_headers) and column < len(headers) - 1 and value is not None:
                        text = format_metric(value, ("total_return_pct","max_drawdown_pct","cagr_pct","sharpe","completed_trades","win_rate","average_trade_return_pct","profit_factor","annual_trade_count_mean","annual_trade_count_median")[column-len(identity_headers)], digits)
                    if column == len(headers) - 1 and error is not None:
                        text = "失敗（點擊查看原因）"
                    item = make_item(value, text, numeric=(column >= (4 if identified else 1) and column < len(headers)-1))
                    if column in (
                        len(identity_headers),
                        len(identity_headers) + 1,
                        len(identity_headers) + 2,
                    ):
                        color_item(item, value)
                    item.setData(Qt.ItemDataRole.UserRole, row)
                    table.setItem(row, column, item)
            table.capture_order()
            table.resizeColumnsToContents()
            if first_success is not None:
                self._show_batch_result(
                    first_success, preview=True
                )
            else:
                self.selected_result_label.setText("目前顯示：沒有成功的回測組合")
                self.status_label.setText("所有參數組合皆執行失敗")
            self._reset_batch_filters()
            self.results_tabs.setCurrentWidget(self.batch_result_page)
            print(
                "[GUI timing] "
                f"batch_presentation_seconds="
                f"{monotonic()-presentation_started:.6f}",
                flush=True,
            )
        except Exception:
            self._failed("批次結果展示失敗：\n" + traceback.format_exc())

    def _select_batch_result(self, row: int, column: int) -> None:
        item = self.batch_table.item(row, column)
        if item is not None:
            try:
                index = int(item.data(Qt.ItemDataRole.UserRole))
                if self._saved_rows:
                    self._open_saved_index(index)
                else:
                    self._show_batch_result(index)
            except Exception:
                self._error("回測結果展示失敗：\n" + traceback.format_exc())

    def _show_batch_result(
        self, index: int, *, preview=False
    ) -> None:
        parameters, result, error = self._batch_results[index]
        if error is not None:
            # Restore the selection of the actually displayed result.
            self._select_displayed_row()
            self._error(error)
            return
        self._report_parameters["strategy_parameters"] = {
            key: str(value) for key, value in parameters.items()
        }
        self._report_parameters["quantity"] = parameters.get("quantity")

        records = getattr(self, "_batch_task_records", [])
        if index < len(records):
            record = records[index]
            if hasattr(record, "task_id"):
                self._select_record_context(record)

        if preview and isinstance(result, NumericalFullResult):
            self._display_summary_result(
                result, details_available=True
            )
        else:
            self._display_result(result)
        self._selected_result_index = index
        self._update_result_identity(index, len(self._batch_results))
        if preview: self._select_displayed_row()

    def _select_displayed_row(self):
        index = getattr(self, "_selected_result_index", None)
        self.batch_table.clearSelection()
        if index is not None:
            for row in range(self.batch_table.rowCount()):
                item = self.batch_table.item(row, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == index:
                    self.batch_table.setCurrentCell(row, 0)
                    self.batch_table.selectRow(row)
                    break

    def _update_result_identity(self, index, count):
        report = self._report_parameters
        labels = {p.key: p.label for p in get_strategy_definition(report["strategy_mode"]).parameters}
        params = "　".join(f"{labels.get(key, key)}：{value}"
                           for key, value in report["strategy_parameters"].items())
        self.selected_result_label.setText(
            f"目前顯示：第 {index + 1} 組／共 {count} 組　｜　"
            f"{report.get('download_symbol') or report['instrument_id']}　｜　{report['strategy']}\n{params}")

    def _completed(self, result: Any) -> None:
        if hasattr(result, "task_id"):
            if self._queue_owner is not None:
                self._save_queued_research_result([result])
                return

            self._research_records = [result]
            self._batch_completed([result])
            if result.success: self._show_batch_result(0)
            return

        try:
            if hasattr(result, "task_id"):
                self._select_record_context(result)
                result = result.result
            self._display_result(result)
            self._update_result_identity(0, 1)
        except Exception:
            self._failed("回測結果展示失敗：\n" + traceback.format_exc())

    def _update_benchmark_display(self, equity=None):
        instrument = self._report_parameters.get("instrument_id", "")
        frames = getattr(self, "_market_frames", {})
        key = hold_key(instrument)
        frame = frames.get(key)
        if frame is None:
            # Older DuckDB: derive only from the saved stock bars, never download.
            try:
                frame = buy_and_hold(self._market_frame, self._report_parameters["initial_cash"], self._report_parameters.get("commission_rate", 0))
                if frame is not None:
                    frames[key] = frame
            except (ValueError, KeyError, TypeError):
                frame = None
        self._benchmark_frame = frame
        self._benchmark_metrics = metrics = benchmark_metrics(frame)
        if not metrics:
            self.benchmark_summary.setText(f"{instrument}：無可用買進持有基準資料。")
            return
        def fmt(value, percent=False):
            return "不適用" if value is None else f"{value:,.{self._display_digits()}f}" + ("%" if percent else "")
        for title, key, pct in (("總報酬率", "total_return_pct", True), ("最大回撤", "max_drawdown_pct", True), ("年化複合報酬率", "cagr_pct", True), ("夏普比率", "sharpe", False)):
            label = self.metric_values[title]
            label.setText(label.text().split(" ／ ")[0] + " ／ " + fmt(metrics[key], pct))
        lines = [f"策略 ／ Buy and Hold | {instrument} | {metrics['start']} 至 {metrics['end']} | {metrics['observations']} 筆"]
        relative = relative_metrics(equity, frame)
        if relative:
            lines.append(f"共同估值日 {relative['observations']} 筆　超額報酬 {fmt(relative['excess_return_pct'])} 百分點　Beta {fmt(relative['beta'])}　Alpha {fmt(relative['alpha_pct'], True)}　IR {fmt(relative['information_ratio'])}")
        else:
            lines.append("相對績效需完整資產曲線及共同估值日。")
        self.benchmark_summary.setText("\n".join(lines))

    def _display_summary_result(
        self, result, *, details_available=False
    ):
        self.result = None
        self.indicator_chart.set_data(None)
        self.performance_charts.set_result(None, None, None, None)
        performance = result.performance
        advanced = dict(performance)


        self._advanced_performance = advanced

        def metric(value, suffix="", scale=1):
            if value is None:
                return "不適用"
            return f"{value * scale:,.{self._display_digits()}f}{suffix}"

        values = {
            "總報酬率": metric(performance["total_return_pct"], "%"),
            "最大回撤": metric(performance["max_drawdown_pct"], "%"),
            "年化複合報酬率": metric(advanced["cagr"], "%", 100),
            "夏普比率": metric(advanced["sharpe"]),
            "交易次數": str(advanced["completed_trades"]),
            "勝率": metric(advanced["win_rate"], "%"),
            "平均交易報酬": metric(
                advanced["average_trade_return_pct"], "%"
            ),
            "獲利因子": metric(advanced["profit_factor"]),
            "年度平均交易次數": metric(advanced.get("annual_trade_count_mean")),
            "年度交易次數中位數": metric(advanced.get("annual_trade_count_median")),
        }

        for title, value in values.items():
            self.metric_values[title].setText(value)
            color_label(self.metric_values[title], None)

        for title, value in (
            ("總報酬率", performance["total_return_pct"]),
            ("最大回撤", performance["max_drawdown_pct"]),
            ("年化複合報酬率", advanced["cagr"]),
            ("平均交易報酬", advanced["average_trade_return_pct"]),
        ):
            color_label(self.metric_values[title], value)

        self._update_benchmark_display()
        self.summary.setText(
            f"訂單：{result.order_count}　"
            f"成交：{result.fill_count}　"
            f"拒絕：{result.rejection_count}　"
            f"未成交：{result.pending_order_count}\n"
            f"期末現金：{result.final_cash}\n"
            f"期末持倉：{result.final_positions}\n"
            f"期末總資產：{performance['final_equity']}"
        )

        message = (
            "完整結果已保存，點擊參數回測結果中的組合載入明細。"
            if details_available
            else "本次為績效摘要模式，不含成交及資產曲線明細。"
        )

        self.performance_summary.setText(message)

        for table in (
            self.fills_table,
            self.equity_table,
            self.rejections_table,
        ):
            table.setRowCount(0)

        self.equity_chart.clear_chart()
        self.market_chart.clear_chart()

        for button in (
            self.export_fills,
            self.export_equity,
            self.export_report,
        ):
            button.setEnabled(False)

        self._display_data_quality()

        self.status_label.setText(
            "回測完成，明細待載入"
            if details_available
            else "摘要回測完成"
        )
        self.progress_bar.setValue(1000)
        self.progress_bar.setFormat("100.0%")

    def _parameter_label(self, key, strategy=None, language=None):
        labels = {}
        if strategy:
            try: labels = {p.key:p.label for p in get_strategy_definition(strategy).parameters}
            except ValueError: pass
            if strategy=='kd': labels['window']='RSV 回看期數'
        else:
            for definition in list_strategies():
                for p in definition.parameters: labels.setdefault(p.key,p.label)
            if "window" in labels: labels["window"]="RSV 回看期數"
        return display_name("param:"+key,language or self._display_language(),labels)

    def _row_groups(self, row):
        item = self.batch_table.item(row, 0)
        if item is None: return ("", "", "", {})
        idx = int(item.data(Qt.ItemDataRole.UserRole))
        if self._saved_rows:
            r = self._saved_rows[idx]
            return (str(r.get('environment_name', '')) + ' | ' + str(r['run_id']), str(r['instrument']), str(r['strategy']), parameter_dict(r['parameters']))
        if idx < len(self._batch_task_records):
            r = self._batch_task_records[idx]
            if hasattr(r,'task_id'): return ("本次回測", str(r.instrument), str(r.strategy_key), dict(r.parameters))
        if idx < len(self._batch_results):
            return ("本次回測", str(self._report_parameters.get('instrument_id', '')), str(self._report_parameters.get('strategy_mode', '')), dict(self._batch_results[idx][0]))
        return ("", "", "", {})

    def _reset_batch_filters(self):
        combo = self.batch_run_filter
        combo.blockSignals(True)
        combo.clear(); combo.addItem("全部批次", None)
        for value in sorted({self._row_groups(i)[0] for i in range(self.batch_table.rowCount())} - {""}):
            combo.addItem(value, value)
        combo.blockSignals(False)
        self._refresh_batch_groups()

    def _refresh_batch_groups(self, *_):
        mode = self.batch_class.currentIndex()
        self.batch_group_label.setText(("分類","股票","策略","策略")[mode])
        run = self.batch_run_filter.currentData()
        combo = self.batch_group_filter
        old = combo.currentText()
        combo.blockSignals(True); combo.clear()
        groups = [self._row_groups(i) for i in range(self.batch_table.rowCount())]
        if mode != 3: combo.addItem("全部")
        if mode:
            combo.addItems(sorted({g[2 if mode==3 else mode] for g in groups if (run is None or g[0]==run) and g[2 if mode==3 else mode]}))
            index = combo.findText(old)
            if index >= 0: combo.setCurrentIndex(index)
        combo.setEditable(mode != 3)
        combo.setEnabled(bool(mode)); combo.blockSignals(False)
        self._batch_group_changed()

    def _batch_group_changed(self,*_):
        active=self.batch_class.currentIndex()==3
        old={k:w.currentText() for k,w in self.batch_parameter_fields.items()}
        previous=getattr(self,'_batch_parameter_strategy',None)
        strategy=self.batch_group_filter.currentText()
        self._batch_parameter_strategy=strategy if active else None
        while self.batch_parameter_form.rowCount(): self.batch_parameter_form.removeRow(0)
        self.batch_parameter_fields={}
        self.batch_parameter_host.setVisible(active)
        if active:
            run=self.batch_run_filter.currentData()
            rows=[g[3] for g in (self._row_groups(i) for i in range(self.batch_table.rowCount())) if g[2]==strategy and (run is None or g[0]==run)]
            keys=list(dict.fromkeys(k for params in rows for k in params))
            for key in keys:
                w=QComboBox(); w.setEditable(True); w.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                w.addItem(''); w.lineEdit().setPlaceholderText('不限')
                w.addItems(sorted({str(r[key]) for r in rows if key in r and r[key] is not None},key=parameter_sort))
                if previous==strategy: w.setEditText(old.get(key,''))
                w.currentTextChanged.connect(self._filter_batch_rows)
                self.batch_parameter_fields[key]=w
                self.batch_parameter_form.addRow(self._parameter_label(key,strategy),w)
            clear=QPushButton('清除參數條件'); clear.clicked.connect(lambda: [w.setEditText('') for w in self.batch_parameter_fields.values()]); self.batch_parameter_form.addRow(clear)
        self._filter_batch_rows()

    def _filter_batch_rows(self, *_):
        mode = self.batch_class.currentIndex()
        run = self.batch_run_filter.currentData()
        group = self.batch_group_filter.currentText()
        conditions={k:w.currentText() for k,w in self.batch_parameter_fields.items()}
        n = 0
        for i in range(self.batch_table.rowCount()):
            g = self._row_groups(i)
            visible = (run is None or g[0] == run)
            if mode==3: visible=visible and g[2]==group and matches_parameters(g[3],conditions)
            elif mode: visible=visible and (group in ('','全部') or g[mode]==group)
            self.batch_table.setRowHidden(i, not visible)
            n += int(visible)
        self.batch_count_label.setText(f"{n:,} / {self.batch_table.rowCount():,} 組")

    def load_saved_rows(self, frame, *, select_first=True):
        if self._worker is not None or self._queue_owner is not None:
            return
        from frontend.components.research_views import METRIC_LABELS
        from frontend.components.result_format import format_metric
        if frame.empty and not self._saved_rows: return
        self._saved_rows = frame.to_dict('records')
        parsed_params=[parameter_dict(r["parameters"]) for r in self._saved_rows]
        self._batch_results = []
        self._batch_task_records = []
        self._selected_result_index = None
        self._research_records = []
        self.export_batch_button.setEnabled(False)
        param_keys=list(dict.fromkeys(k for params in parsed_params for k in params))
        keys = ['environment_name','instrument','strategy','backend', *['param:'+k for k in param_keys], *METRIC_LABELS, 'holding_return_pct','excess_return_pct','status']
        headers = [self._parameter_label(k[6:]) if k.startswith('param:') else display_name(k,self._display_language()) for k in keys]
        table = self.batch_table
        table.setRowCount(0); table.setColumnCount(len(keys)); table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(self._saved_rows))
        first = None
        for i, r in enumerate(self._saved_rows):
            if first is None and r.get('status') == 'completed': first = i
            for j, k in enumerate(keys):
                v = parsed_params[i].get(k[6:]) if k.startswith('param:') else r.get(k)
                text = format_metric(v,k,self._display_digits()) if k in METRIC_LABELS or k in ('holding_return_pct','excess_return_pct') else str(v if v is not None else '')
                if k == 'status': text = {'completed':'完成','failed':'失敗','skipped':'跳過'}.get(v,text)
                item = make_item(v,text,numeric=k.startswith("param:") or k in METRIC_LABELS or k.endswith("_pct")); item.setData(Qt.ItemDataRole.UserRole,i)
                if k.endswith('_pct'): color_item(item,v)
                table.setItem(i,j,item)
        table.capture_order(); table.resizeColumnsToContents()

        self.batch_class.setCurrentIndex(0)
        self._reset_batch_filters()
        if select_first and first is not None:
            try:
                self._open_saved_index(first)
                self._select_displayed_row()
            except Exception as exc: self.selected_result_label.setText('已載入績效表；明細無法還原：'+str(exc))
        elif first is None:
            self.result = None
            self.equity_chart.clear_chart(); self.market_chart.clear_chart()
            self.indicator_chart.set_data(None); self.performance_charts.set_result(None,None,None,None)
            for t in (self.fills_table,self.equity_table,self.rejections_table): t.setRowCount(0)
            for label in self.metric_values.values(): label.setText("不適用")
            self.selected_result_label.setText('目前顯示：沒有成功的回測組合')
            self.benchmark_summary.setText('尚無個股基準資料')
        self.results_tabs.setCurrentWidget(self.batch_result_page)

    def _open_saved_index(self, index):
        r = self._saved_rows[index]
        if r.get('status') != 'completed':
            self._error(str(r.get('error') or '此組未成功')); return
        path = Path(r['_source_file'])
        if path.suffix.lower() != '.duckdb': path = path.with_name('results.duckdb')
        if not path.is_file():
            self.selected_result_label.setText('僅有績效摘要；缺少 DuckDB 明細')
            self.result = None
            self.equity_chart.clear_chart(); self.market_chart.clear_chart()
            self.indicator_chart.set_data(None); self.performance_charts.set_result(None,None,None,None)
            self.benchmark_summary.setText('未保存基準明細')
            for t in (self.fills_table,self.equity_table,self.rejections_table): t.setRowCount(0)
            from frontend.components.result_format import format_metric
            keys = ('total_return_pct','max_drawdown_pct','cagr_pct','sharpe','completed_trades','win_rate','average_trade_return_pct','profit_factor','annual_trade_count_mean','annual_trade_count_median')
            for label,key in zip(self.metric_values.values(),keys):
                label.setText(format_metric(r.get(key),key,self._display_digits())); color_label(label,r.get(key) if key.endswith('_pct') else None)
            self._selected_result_index=index
            self.summary.setText('僅保存績效摘要；沒有交易明細。')
            self.performance_summary.setText('舊版 CSV 績效摘要')
            self.data_quality_summary.setText('詳情請查看原始 Metadata。')
            self.audit_raw.clear()
            for b in (self.export_fills,self.export_equity,self.export_report): b.setEnabled(False)
            self.status_label.setText('已載入摘要'); self.progress_bar.setValue(1000); self.progress_bar.setFormat('100.0%')
            return
        self.open_saved_result(path,str(r['task_id']),r)
        self._selected_result_index = index
        self._update_result_identity(index, len(self._saved_rows))

    def open_saved_result(self, path, task_id, row):
        from backend.research.batch_duckdb import read_metadata, restore_result, read_market
        if self._worker is not None:
            raise RuntimeError("回測執行中。")
        meta = read_metadata(path)
        result = restore_result(path, task_id)
        env = meta["environment"]
        strategy = str(row["strategy"])
        instrument = str(row["instrument"])
        params = json.loads(row["parameters"])
        self._report_parameters = dict(env, **(meta.get("computing") or {}))
        self._report_parameters.update(instrument_id=instrument, strategy_mode=strategy,
            strategy=get_strategy_definition(strategy).label, strategy_parameters=params,
            quantity=params.get("quantity"), download_symbol="", task_id=task_id,
            backend=str(row["backend"]), total_tasks=meta.get("task_count", 1))
        self._market_frame = read_market(path, instrument)
        self._market_frames = {instrument: self._market_frame, hold_key(instrument): read_market(path, hold_key(instrument))}
        self._benchmark_frame = None
        self._benchmark_metrics = {}
        self._audits_by_instrument = meta.get("audits") or {}
        self._audit_info = (meta.get("audits") or {}).get(instrument, {})
        self._display_result(result)
        for i, saved in enumerate(self._saved_rows):
            if str(saved['run_id']) == str(row['run_id']) and str(saved['task_id']) == str(task_id):
                self._selected_result_index = i
                break
        self.selected_result_label.setText(f"已匯入：{instrument} | {strategy} | {task_id}")
        # Details can be exported, but do not use a previous run's report records.
        self.export_report.setEnabled(False)
        # Keep current tab and full parameter table available.

    def _display_result(self, result: Any) -> None:
        if isinstance(result, BacktestSummary):
            self._display_summary_result(result)
            return

        self.result = result
        self.indicator_chart.digits=self._display_digits()
        self.indicator_chart.language=self.equity_chart.language=self.performance_charts.language=self._display_language()
        self.indicator_chart.set_data(getattr(result, "indicator_data", None))

        fills = self._fills_frame(result)
        equity = result.equity_curve.copy()
        # Draw after selecting the per-stock benchmark below.

        performance = analyze_equity(
            equity_curve=equity,
            initial_cash=self._report_parameters["initial_cash"],
        )

        advanced = analyze_advanced(equity, result.fills)

        audit = getattr(self, "_audit_info", {})

        if audit.get("missing_dates"):
            advanced["rules"]["sharpe"] += "; missing sessions may affect annualization"

        self._advanced_performance = advanced
        def metric(value, suffix="", scale=1):
            return "不適用" if value is None else f"{value * scale:,.{self._display_digits()}f}{suffix}"
        for title, value in {
            "年化複合報酬率": metric(advanced["cagr"], "%", 100),
            "夏普比率": metric(advanced["sharpe"]),
            "交易次數": str(advanced["completed_trades"]),
            "勝率": metric(advanced["win_rate"], "%"),
            "平均交易報酬": metric(advanced["average_trade_return_pct"], "%"),
            "獲利因子": metric(advanced["profit_factor"]),
            "年度平均交易次數": metric(advanced.get("annual_trade_count_mean")),
            "年度交易次數中位數": metric(advanced.get("annual_trade_count_median")),
        }.items():
            self.metric_values[title].setText(value)

        self.metric_values["總報酬率"].setText(metric(performance["total_return_pct"], "%"))
        self.metric_values["最大回撤"].setText(metric(performance["max_drawdown_pct"], "%"))
        for title, value in (("總報酬率", performance["total_return_pct"]),
                             ("最大回撤", performance["max_drawdown_pct"]),
                             ("年化複合報酬率", advanced["cagr"]),
                             ("平均交易報酬", advanced["average_trade_return_pct"])):
            color_label(self.metric_values[title], value)
        self._update_benchmark_display(equity)
        self.equity_chart.digits = self.performance_charts.digits = self._display_digits()
        self.equity_chart.set_equity(equity, initial_equity=self._report_parameters["initial_cash"], benchmark=self._benchmark_frame)
        self.performance_charts.set_result(equity, self._report_parameters["initial_cash"], advanced, self._benchmark_frame)
        self.market_chart.clear_chart()
        if self._market_frame is not None:
            self.market_chart.set_market(
                self._market_frame,
                result.fills,
                self._report_parameters["source_mode"],
            )

        self.performance_summary.setText(
            "績效分析\n"
            f"總報酬率：{performance['total_return_pct']:.2f}%　"
            f"最大回撤：{performance['max_drawdown_pct']:.2f}%\n"
            f"資產變化：{performance['absolute_return']:,.2f}　"
            f"最高資產：{performance['highest_equity']:,.2f}　"
            f"最低資產：{performance['lowest_equity']:,.2f}\n"
            f"績效資料點數：{performance['equity_points']}"
            "\n以上為估值點績效，非年化指標；進度完成不代表訂單全部成交。"
        )
        if not result.fills:
            self.performance_summary.setText(
                self.performance_summary.text() + "\n本次無成交，未產生已實現交易績效。"
            )

        rejected = pd.DataFrame(
            [
                {
                    "order_id": entry.order.order_id,
                    "reason": entry.reason,
                }
                for entry in result.rejections
            ],
            columns=["order_id", "reason"],
        )

        self._show_table(self.fills_table, fills)
        self._show_table(self.equity_table, equity)
        self._show_table(self.rejections_table, rejected)

        self.export_fills.setEnabled(True)
        self.export_equity.setEnabled(True)
        self.export_report.setEnabled(True)

        self.summary.setText(
            f"訂單：{len(result.orders)}　"
            f"成交：{len(result.fills)}　"
            f"拒絕：{len(result.rejections)}　"
            f"未成交：{len(result.pending_orders)}\n"
            f"期末現金：{result.final_cash}　"
            f"期末持倉：{result.final_positions}\n"
            f"期末總資產："
            f"{equity.iloc[-1]['equity'] if not equity.empty else '無資料'}"
        )

        self._display_data_quality()
        self.status_label.setText("回測完成")
        self.progress_bar.setValue(1000)
        self.progress_bar.setFormat("100.0%")

    def _display_data_quality(self):
        parameters = self._report_parameters
        audit = getattr(self, "_audit_info", {})

        source_mode = parameters.get("source_mode", "")

        if source_mode == "yfinance":
            source_text = "yfinance"
        elif source_mode == "sqlite":
            source_text = "SQLite"
        elif source_mode == "csv":
            source_text = "本機 CSV"
        else:
            source_text = str(source_mode)

        quality_lines = [
            f"資料來源：{source_text}",
            f"股票代碼：{parameters.get('download_symbol') or parameters.get('instrument_id', 'N/A')}",
        ]

        if source_mode == "yfinance":
            expected = audit.get("expected_sessions")
            observed = audit.get("observed_sessions")
            missing = audit.get("missing_dates", [])
            coverage = audit.get("coverage_ratio")
            policy = audit.get("missing_data_policy", "strict")

            policy_names = {
                "strict": "嚴格模式",
                "skip_annotated": "跳過並註記",
                "retry_then_skip_annotated":
                    "先重新下載，再跳過並註記",
                "ask_each_time": "逐一確認",
            }

            quality_lines.extend([
                "",
                f"要求期間：{audit.get('start', 'N/A')} 至 {audit.get('requested_end_inclusive', 'N/A')}",
                f"實際截止：{audit.get('effective_end_inclusive', 'N/A')}",
                f"最後行情日期：{audit.get('last_bar_date', 'N/A')}",
                f"已取得行情：{observed if observed is not None else 'N/A'} 筆",
                f"預期交易日：{expected if expected is not None else 'N/A'} 天",
            ])

            if isinstance(coverage, (int, float)):
                quality_lines.append(
                    f"資料覆蓋率：{coverage * 100:.2f}%"
                )

            quality_lines.extend([
                f"缺漏交易日：{len(missing)} 天",
                "缺漏日期："
                + (
                    "、".join(str(day) for day in missing)
                    if missing else "無"
                ),
                f"處理方式：{policy_names.get(policy, str(policy))}",
            ])

            if audit.get("truncation_reason"):
                quality_lines.append(
                    "日期說明："
                    + str(audit["truncation_reason"])
                )

            if missing:
                quality_lines.append(
                    "資料不完整：缺漏日不建立虛擬行情；"
                    "夏普比率依已觀察日報酬估計，缺漏可能影響年化；最大回撤僅依已觀察估值計算。"
                )

            quality_lines.append(
                "行情公布時間為推估值，"
                "並非已驗證的歷史公布時間。"
            )

        elif source_mode == "sqlite":
            exclusions = tuple(
                audit.get("exclusions", ())
            )

            quality_lines.extend([
                f"資料庫：{audit.get('database', 'N/A')}",
                f"行情批次：{audit.get('batch_id', 'N/A')}",
                f"排除行情資料：{len(exclusions)} 筆",
                "公布時間模型："
                + str(audit.get("availability", "N/A")),
            ])

            if exclusions:
                quality_lines.append(
                    "排除紀錄：\n"
                    + "\n".join(map(str, exclusions))
                )

        elif source_mode == "csv":
            quality_lines.append(
                "行情檔案："
                + str(parameters.get("csv_filename") or "N/A")
            )
            quality_lines.append(
                "CSV 日曆驗證結果如下。"
            )

        if source_mode != "yfinance":
            quality_lines.append(f"日曆驗證：{audit.get('calendar_validation', 'unverified')}")
            if audit.get("calendar_validation_reason"):
                quality_lines.append(str(audit["calendar_validation_reason"]))
            if audit.get("missing_dates"):
                quality_lines.append(f"缺漏交易日：{audit['missing_dates']}；夏普比率按有效估值計算，可能受缺漏影響。")
        quality_lines.append(f"政策來源：{audit.get('policy_source', 'unknown')}")
        if audit.get("closed_blank_dates"):
            quality_lines.append(f"排除休市空白占位：{audit['closed_blank_dates']}")
        if audit.get("calendar_conflict_dates"):
            quality_lines.append(f"排除日曆／行情衝突：{audit['calendar_conflict_dates']}（依選定日曆；原始證據見技術紀錄）")
        if audit.get("invalid_row_dates"):
            quality_lines.append(f"排除無效行情：{audit['invalid_row_dates']}")
        self.data_quality_summary.setText(
            "\n".join(quality_lines)
        )

        self.audit_raw.setPlainText(
            json.dumps(
                audit,
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
        self.audit_toggle.setChecked(False)

    def _failed(self, message: str) -> None:
        self.status_label.setText("回測失敗")
        self.progress_bar.setFormat("執行失敗")
        self.eta_label.setText(
            "回測已中止，ETA 不再更新"
        )
        self.result = None
        self.indicator_chart.set_data(None)
        self._selected_result_index = None
        self.selected_result_label.setText("目前顯示：回測失敗，無可用結果")
        self.benchmark_summary.setText("本次回測失敗，無基準比較。")
        self.performance_charts.set_result(None, None, None, None)
        self.batch_table.clearSelection()
        self._market_frame = None
        for label in self.metric_values.values():
            label.setText("不適用")
            color_label(label, None)
        self.equity_chart.clear_chart()
        self.market_chart.clear_chart()
        for table in (self.fills_table, self.equity_table, self.rejections_table):
            table.setRowCount(0)
        self.summary.setText(
            "本次回測失敗，沒有可展示的完成結果。"
        )
        self.performance_summary.setText(
            "績效分析未完成"
        )
        self.data_quality_summary.setText(
            "本次回測未完成，沒有可展示的行情品質結果。"
        )
        self.audit_raw.clear()
        self.audit_toggle.setChecked(False)
        self.export_fills.setEnabled(False)
        self.export_equity.setEnabled(False)
        self.export_report.setEnabled(False)
        self._error(message)

    def _finished(self) -> None:
        self.run_button.setEnabled(True)

        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

        if self._queue_owner is not None:
            owner = self._queue_owner
            saved = self._queue_saved_result
            error = self._queue_error

            self._research_records = []
            self._research_environment = None
            self._research_computing = None
            self._batch_task_records = []
            self._batch_results = []
            self._market_frames = {}
            self._market_frame = None
            self._audits_by_instrument = {}
            self._audit_info = {}
            self.result = None
            self.indicator_chart.set_data(None)

            self._queue_saved_result = None
            self._queue_error = None

            owner.on_finished(saved, error)


    def _write_batch_research_result(
        self, records, source_environment=None
    ):
        if self._research_environment is None:
            raise ValueError("缺少原始回測設定。")

        directory = self.settings.output_directory(
            "backtests"
        )

        return save_batch_result(
            directory,
            records,
            environment=self._research_environment,
            computing=self._research_computing,
            audits=getattr(
                self, "_audits_by_instrument", {}
            ),
            source_environment=source_environment,
            market_frames=(getattr(self, "_market_frames", {}) or
                           ({records[0].instrument: self._market_frame} if records and self._market_frame is not None else {})),
        )

    def _save_queued_research_result(self, records):
        try:
            saved = self._write_batch_research_result(
                records,
                self._queue_environment_path,
            )

            self._queue_saved_result = saved

            self.status_label.setText(
                f"已儲存 {saved['total']:,} 組"
            )

        except Exception as exc:
            self._queue_error = (
                f"批次結果儲存失敗：{exc}"
            )

    def _export_batch_research_result(self):
        if self._worker is not None:
            return

        try:
            if not self._research_records:
                raise ValueError("沒有可匯出的批次結果。")

            saved = self._write_batch_research_result(
                self._research_records
            )

            self.status_label.setText(
                f"已匯出：{saved['directory']}"
            )

            QMessageBox.information(
                self,
                "批次結果匯出完成",
                str(saved["directory"]),
            )

        except Exception as exc:
            self._error(str(exc))

    def _export_research_report(self) -> None:
        """Export the completed backtest as a research folder."""

        if self.result is None:
            self._error("尚無可匯出的回測結果。")
            return

        try:
            parent_directory = QFileDialog.getExistingDirectory(
                self,
                "選擇研究報告存放位置",
                str(self.settings.output_directory("reports")),
            )

            if not parent_directory:
                return

            parameters = getattr(
                self, "_report_parameters", None
            )

            if not isinstance(parameters, dict):
                raise ValueError(
                    "缺少本次回測的原始參數紀錄。"
                )

            equity = self.result.equity_curve.copy()

            performance = analyze_equity(
                equity_curve=equity,
                initial_cash=parameters["initial_cash"],
            )

            folder_name = (
                f"research_{datetime.now():%Y%m%d_%H%M%S}_"
                f"{uuid.uuid4().hex[:8]}"
            )

            folder = Path(parent_directory) / folder_name
            folder.mkdir(parents=False, exist_ok=False)

            self._fills_frame(self.result).to_csv(
                folder / "fills.csv",
                index=False,
                encoding="utf-8-sig",
            )

            equity.to_csv(
                folder / "equity.csv",
                index=False,
                encoding="utf-8-sig",
            )

            report = {
                "format_version": "1.0.0",
                "application": "Backtest_v4",
                "generated_at": (
                    datetime.now().astimezone().isoformat()
                ),
                "parameters": parameters,
                "data_audit": getattr(
                    self, "_audit_info", {}
                ),
                "performance": {
                    key: str(value)
                    for key, value in performance.items()
                },
                "advanced_performance": getattr(self, "_advanced_performance", {}),
                "execution": {
                    "orders": len(self.result.orders),
                    "fills": len(self.result.fills),
                    "rejections": len(
                        self.result.rejections
                    ),
                    "pending_orders": len(
                        self.result.pending_orders
                    ),
                    "final_cash": str(
                        self.result.final_cash
                    ),
                    "final_positions": str(
                        self.result.final_positions
                    ),
                },
                "notes": [
                    "Equity is marked to market at the available "
                    "backtest valuation points.",
                    "Estimated publication timestamps are not "
                    "verified historical release times.",
                    "Performance metrics are event-series metrics; "
                    "no annualization or Sharpe ratio is implied.",
                ],
            }

            (folder / "performance.json").write_text(
                json.dumps(
                    report,
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                ) + "\n",
                encoding="utf-8",
            )

            results = self.results_tabs
            results.setCurrentWidget(self.equity_chart)
            # Reveal the analysis page even after its widgets were reparented.
            child = results
            while child.parentWidget() is not None:
                parent = child.parentWidget()
                if isinstance(parent, QTabWidget):
                    for index in range(parent.count()):
                        page = parent.widget(index)
                        if page is results or page.isAncestorOf(results):
                            parent.setCurrentIndex(index)
                            break
                child = parent
            QApplication.processEvents()

            picture = self.equity_chart.grab()

            if picture.isNull():
                raise RuntimeError(
                    "無法擷取績效圖表。"
                )

            if not picture.save(
                str(folder / "performance.png"),
                "PNG",
            ):
                raise OSError(
                    "績效圖表 PNG 儲存失敗。"
                )

            self.status_label.setText(
                f"研究報告已匯出：{folder}"
            )

            QMessageBox.information(
                self,
                "研究報告匯出完成",
                f"已建立研究報告：\n{folder}",
            )

        except Exception as exc:
            self._error(
                "研究報告匯出失敗："
                f"{type(exc).__name__}: {exc}"
            )

    def _export(self, kind: str) -> None:
        if self.result is None:
            return

        try:
            frame = (
                self._fills_frame(self.result)
                if kind == "fills"
                else self.result.equity_curve
            )

            directory = self.settings.output_directory(
                "backtests"
            )

            filename, _ = QFileDialog.getSaveFileName(
                self,
                "匯出回測結果",
                str(directory / f"{kind}.xlsx"),
                "Excel Files (*.xlsx)",
            )

            if not filename:
                return

            path = Path(filename)
            if path.suffix.lower() != ".xlsx":
                path = path.with_suffix(".xlsx")

            if path.exists():
                answer = QMessageBox.question(
                    self,
                    "確認覆寫",
                    f"檔案已存在，是否覆寫？\n{path}",
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

            from backend.research.indicator_research import write_table_xlsx
            write_table_xlsx(frame, path)

            self.status_label.setText(f"已匯出：{path}")

        except Exception as exc:
            self._error(str(exc))

    def _error(self, message: str) -> None:
        if self._queue_owner is not None:
            self._queue_error = str(message)
            self.status_label.setText(str(message))
            return

        show_error(self, "回測操作失敗", message)

    def closeEvent(self, event: Any) -> None:
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.warning(
                self,
                "回測執行中",
                "請在回測完成後關閉視窗。",
            )
            event.ignore()
            return
        super().closeEvent(event)
