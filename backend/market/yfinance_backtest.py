"""Download a validated, calendar-adapted TWSE daily snapshot in memory."""

from datetime import date, datetime, timedelta, timezone
from copy import deepcopy
import re
from zoneinfo import ZoneInfo

import pandas as pd

from backend.settings.app_settings import (
    MARKET_DATA_POLICIES,
    validate_market_data_policy,
)

from backend.backtest.backtest_market_adapter import (
    prepare_daily_backtest_bars, apply_daily_missing_policy, expected_daily_sessions,
    classify_daily_rows, attach_daily_issues, needs_daily_policy,
)
from backend.market.calendar_providers.exchange_provider import fetch_market_calendar


class YFinanceDataError(ValueError):
    """Expected input, download or market-data validation failure."""


MISSING_DATA_POLICIES = MARKET_DATA_POLICIES


class _RetryableDownloadError(RuntimeError):
    """A provider failure eligible for retry."""


def _taipei_today():
    return datetime.now(ZoneInfo("Asia/Taipei")).date()


def download_twse_snapshot(
    symbol: str,
    start: date,
    end: date,
    *,
    timeout: float = 20,
    today=None,
    missing_data_policy: str = "strict",
    include_adjusted_close: bool = False,
    confirm_missing=None,
    policy_source="explicit",
    cache_path=None, cache_max_age_hours=0,
):
    """Download validated data with explicit policy handling."""

    try:
        policy = validate_market_data_policy(
            missing_data_policy
        )

        if policy == "ask_each_time" and not callable(
            confirm_missing
        ):
            raise YFinanceDataError(
                "ask_each_time requires a confirmation callback."
            )

        # Freeze the effective date across retry attempts.
        current_date = (today or _taipei_today)()

        def fetch(effective_policy, force_refresh=False):
            return _download_twse_snapshot(
                symbol,
                start,
                end,
                timeout=timeout,
                today=lambda: current_date,
                missing_data_policy=effective_policy,
                include_adjusted_close=include_adjusted_close,
                cache_path=cache_path, cache_max_age_hours=cache_max_age_hours,
                force_refresh=force_refresh,
            )

        retry_count = 0
        retry_errors = []
        confirmation = None

        if policy == "retry_then_skip_annotated":

            first = None

            try:
                first = fetch("skip_annotated")
            except _RetryableDownloadError as exc:
                retry_errors.append(str(exc))

            if first is None or needs_daily_policy(first[1]):

                retry_count = 1

                try:
                    second = fetch("skip_annotated", force_refresh=True)

                except _RetryableDownloadError as exc:
                    retry_errors.append(str(exc))

                    if first is None:
                        raise

                    second = None

                if first is None:
                    selected = second

                elif second is None:
                    selected = first

                elif (
                    (second[1]["missing_count"], second[1]["policy_issue_count"])
                    <= (first[1]["missing_count"], first[1]["policy_issue_count"])
                ):
                    selected = second

                else:
                    selected = first

                frame, audit = selected
                audit["retry_attempt_audits"] = [deepcopy(item[1]) for item in (first, second) if item is not None]

                audit["retry_selection"] = (
                    "first" if selected is first else "retry"
                )

            else:
                frame, audit = first

        elif policy == "ask_each_time":

            frame, audit = fetch("skip_annotated")

            audit["missing_data_policy"] = policy
            audit["policy_source"] = policy_source
            apply_daily_missing_policy(audit, confirm_missing)
            confirmation = audit.get("confirmation")

        else:
            frame, audit = fetch(policy)

        audit["missing_data_policy"] = policy
        audit["policy_source"] = policy_source
        audit["retry_count"] = retry_count
        audit["retry_errors"] = retry_errors
        audit["confirmation"] = confirmation

        return frame, audit

    except YFinanceDataError:
        raise

    except (
        ValueError,
        _RetryableDownloadError,
    ) as exc:
        raise YFinanceDataError(str(exc)) from exc


def _download_twse_snapshot(
    symbol,
    start,
    end,
    *,
    timeout,
    today,
    missing_data_policy="strict",
    include_adjusted_close=False,
    cache_path=None, cache_max_age_hours=0, force_refresh=False,
):
    taipei_today = (today or _taipei_today)()
    if not re.fullmatch(r"[0-9]{4,6}\.TW", symbol, flags=re.IGNORECASE):
        raise ValueError("僅支援 TWSE 股票代碼，例如 2330.TW。")
    if start > end:
        raise ValueError("開始日期不得晚於結束日期。")
    effective_end = min(end, taipei_today - timedelta(days=1))
    if effective_end < start:
        raise ValueError("所選期間沒有可驗證的完整日線日期")
    end_exclusive = effective_end + timedelta(days=1)
    calendar = deepcopy(
        fetch_market_calendar(
            "TWSE",
            "XTAI",
            start.isoformat(),
            end_exclusive.isoformat(),
        )
    )

    # 不再使用人工維護的休市例外表。
    # 交易日判斷完全依照 exchange_calendars。
    # 日曆未收錄的臨時休市，交由既有缺漏資料政策處理。
    corrections = []
    expected = expected_daily_sessions(calendar, start, effective_end)
    if not expected:
        raise ValueError("有效期間無交易日")
    try:
        import yfinance as yf
    except ImportError as exc:
        raise ImportError("缺少 yfinance；請安裝相容版本後重試。") from exc
    symbol = symbol.upper()
    def download(left, right):
        try:
            return yf.download(symbol, start=left, end=right,
                               interval="1d", auto_adjust=False, progress=False,
                               threads=False, timeout=timeout, multi_level_index=True)
        except Exception as exc:
            raise _RetryableDownloadError(f"yfinance 下載失敗或逾時：{type(exc).__name__}: {exc}") from exc

    def clean(candidate, left, right):
        expected_part = {d for d in expected if left <= d < right}
        labels = candidate.index.strftime("%Y-%m-%d")
        if not expected_part or set(labels) != expected_part:
            return False
        fields = ["open", "high", "low", "close", "volume"]
        adjusted = "adj close" if "adj close" in candidate.columns else None
        if include_adjusted_close and adjusted is None:
            return False
        try:
            keep, issues = classify_daily_rows(candidate, labels, expected_part,
                required_columns=fields, adjusted_column=adjusted)
            return bool(keep.all() and not issues)
        except (ValueError, TypeError, KeyError):
            return False

    left, right = start.isoformat(), end_exclusive.isoformat()
    cache = None
    if cache_path is not None:
        from backend.market.provider_cache import DailyCache
        cache = DailyCache(cache_path, symbol, getattr(yf, "__version__", "unknown"), cache_max_age_hours)
        raw = cache.obtain(left, right, download, clean, force=force_refresh)
        retrieved = cache.retrieved_at
    else:
        raw = download(left, right)
        retrieved = datetime.now(timezone.utc).isoformat()
    if raw is None or raw.empty:
        raise _RetryableDownloadError("下載結果為空；股票代碼無效、期間無資料或網路下載失敗。")
    raw = raw.copy(deep=True)
    if isinstance(raw.columns, pd.MultiIndex):
        if symbol not in raw.columns.get_level_values(-1):
            raise ValueError("下載資料中的股票代碼不符合所選代碼。")
        raw = raw.xs(symbol, axis=1, level=-1, drop_level=True)
    raw.columns = [str(c).lower() for c in raw.columns]
    columns = ["open", "high", "low", "close", "volume"]
    if raw.columns.duplicated().any() or not set(columns).issubset(raw.columns):
        raise ValueError("下載資料缺少或重複 OHLCV 欄位。")
    index = pd.DatetimeIndex(raw.index)
    if index.tz is not None:
        index = index.tz_convert("Asia/Taipei").tz_localize(None)
    if index.hasnans or not index.equals(index.normalize()):
        raise ValueError("下載資料包含無效或非午夜的日線日期標籤。")
    days = index.normalize()
    if days.has_duplicates or not days.is_monotonic_increasing:
        raise ValueError("下載資料的日期重複或順序不正確。")
    if any(day.date() < start or day.date() > effective_end for day in days):
        raise ValueError("下載資料超出選擇期間。")
    received_dates = set(days.strftime("%Y-%m-%d"))

    if include_adjusted_close and "adj close" not in raw.columns:
        raise ValueError("缺少 Adj Close，無法使用還原價格。")
    date_labels = days.strftime("%Y-%m-%d")
    keep_mask, issues = classify_daily_rows(
        raw, date_labels, expected, required_columns=columns,
        adjusted_column="adj close" if include_adjusted_close else None,
    )
    absent_dates = sorted(expected - received_dates)
    frame = raw.iloc[keep_mask][columns].copy().reset_index(drop=True)
    for column in columns:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
    if include_adjusted_close:
        frame["adj_close"] = pd.to_numeric(raw.iloc[keep_mask]["adj close"], errors="raise").to_numpy()
    days = days[keep_mask]
    observed = set(days.strftime("%Y-%m-%d"))
    missing_dates = sorted(expected - observed)
    quality = attach_daily_issues({
        "missing_dates": missing_dates, "missing_data_policy": missing_data_policy,
        "symbol": symbol, "instrument_id": "TWSE:" + symbol[:-3],
        "source_mode": "yfinance", "interval": "1d",
    }, issues)
    if frame.empty:
        raise _RetryableDownloadError(
            "所選期間沒有有效行情資料；"
            f"空白行情日期：{quality['blank_row_dates']}；"
            f"缺少資料列日期：{absent_dates}；evidence={issues!r}"
        )
    apply_daily_missing_policy(quality, strict_message=(
        f"缺少交易日日線：{missing_dates}；"
        f"空白行情日期：{quality['blank_row_dates']}；"
        f"最新有效行情日期：{max(observed)}；目前使用嚴格模式。"
    ))

    instrument = "TWSE:" + symbol[:-3]
    frame["instrument_id"] = instrument
    frame["interval"] = "1d"
    frame["timestamp"] = days.tz_localize("Asia/Taipei").tz_convert("UTC")
    frame["source"] = "yfinance"
    snapshot = prepare_daily_backtest_bars(frame, calendar, availability_mode="estimated", delay_seconds=0)
    audit = {"source_mode": "yfinance", "symbol": symbol, "instrument_id": instrument,
             "downloaded_at": retrieved, "start": start.isoformat(), "end_inclusive": end.isoformat(),
             "requested_end_inclusive": end.isoformat(), "effective_end_inclusive": effective_end.isoformat(),
             "last_bar_date": days[-1].strftime("%Y-%m-%d"),
             "truncation_reason": "僅納入台北當日前已完成的日線日期" if effective_end < end else None,
             "calendar_corrections": corrections,
             "availability": "estimated:calendar_close_plus_delay:0s", "exclusions": (),
             "calendar": calendar.get("provenance", {}), "rows": len(snapshot)}

    audit.update(quality)
    audit.update({
        "missing_data_policy": missing_data_policy,
        "missing_dates": missing_dates,
        "missing_count": len(missing_dates),
        "absent_row_dates": absent_dates,
        "absent_row_count": len(absent_dates),
        "expected_sessions": len(expected),
        "observed_sessions": len(observed),
        "coverage_ratio": len(observed) / len(expected),
        "first_expected_session": min(expected),
        "second_expected_session": (
            sorted(expected)[1] if len(expected) > 1 else None
        ),
        "last_expected_session": max(expected),
        "data_complete": not missing_dates,
        "execution_safety": (
            "pending_validation"
            if missing_dates
            else "complete"
        ),
    })

    if include_adjusted_close:
        adjusted_by_date = pd.Series(frame["adj_close"].to_numpy(), index=days.strftime("%Y-%m-%d"))
        snapshot["adj_close"] = adjusted_by_date.reindex(snapshot["trading_date"].astype(str)).to_numpy()
        if snapshot["adj_close"].isna().any():
            raise ValueError("還原收盤價日期對齊失敗。")
    if cache is not None:
        # Only store a complete clean response, and revalidate it on every hit.
        if not missing_dates and not issues:
            raw.index = index
            if clean(raw, left, right):
                cache.remember(raw, left, right)
        audit["provider_cache"] = {**cache.audit, "oldest_at": cache.oldest_at}
    return snapshot.copy(deep=True), audit
