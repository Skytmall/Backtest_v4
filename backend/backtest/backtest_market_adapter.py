"""
Backtest Market Adapter
Version: 1.1.0

Convert daily market date labels into calendar-grounded
execution and information-availability timestamps.

Strict and estimated modes share the same original OHLCV.
No source database records are modified.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import math

import pandas as pd

from backend.storage.market_database import query_market_data
from backend.settings.app_settings import validate_market_data_policy
from backend.market.market_calendar import (
    get_day_status,
    get_trading_sessions,
)


__version__ = "1.1.0"

AVAILABILITY_MODES = ("strict", "estimated")

_REQUIRED = {
    "instrument_id",
    "timestamp",
    "interval",
    "open",
    "high",
    "low",
    "close",
    "volume",
}


def _utc_timestamp(value: object, name: str) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError(f"{name} is missing.")

    if timestamp.tzinfo is None:
        raise ValueError(f"{name} must include timezone.")

    return timestamp.tz_convert("UTC")


def expected_daily_sessions(calendar, start, end):
    expected = set()
    for day in pd.date_range(start, end).strftime("%Y-%m-%d"):
        record = calendar["days"].get(day)
        if not record or record.get("status") not in ("trading", "closed"):
            raise ValueError(f"交易日曆日期狀態未知：{day}")
        if record["status"] == "trading":
            expected.add(day)
    return expected


def daily_coverage_audit(dates, calendar, start, end, *, policy,
                         source, instrument, policy_source="explicit"):
    """Measure coverage AFTER classify_daily_rows has isolated bad rows.

    Unexpected dates here are an invariant violation, not a second policy.
    """
    policy = validate_market_data_policy(policy)
    expected = expected_daily_sessions(calendar, start, end)
    observed = list(dates)
    if not expected or not observed or len(set(observed)) != len(observed):
        raise ValueError("Empty sessions, empty observations or duplicate market dates.")
    unexpected = sorted(set(observed) - expected)
    if unexpected:
        raise ValueError(f"Non-trading/out-of-range market dates: {unexpected}")
    missing = sorted(expected - set(observed))
    return {
        "source_mode": source, "instrument_id": instrument, "interval": "1d",
        "missing_data_policy": policy, "policy_source": policy_source,
        "calendar_validation": "verified",
        "start": str(start), "effective_end_inclusive": str(end),
        "missing_dates": missing, "missing_count": len(missing),
        "expected_sessions": len(expected), "observed_sessions": len(observed),
        "coverage_ratio": len(observed) / len(expected),
        "data_complete": not missing,
        "last_bar_date": max(observed),
        "execution_safety": "pending_validation" if missing else "complete",
        "calendar": calendar.get("provenance", {}),
    }


def classify_daily_rows(data, dates, expected, *, required_columns, adjusted_column=None):
    """Classify rows without mutating input or interpreting a policy.

    Known closed dates with prices are conflicts, not proven placeholders.
    Dates must already be mapped into a verified calendar/range. Structural
    ambiguity (duplicate dates, unknown calendar, missing schema) is not
    repairable by dropping individual rows.
    """
    labels = pd.Index(dates, dtype=str)
    if len(labels) != len(data) or labels.has_duplicates or not labels.is_monotonic_increasing:
        raise ValueError("Daily date labels are duplicate, unsorted or misaligned.")
    required = list(required_columns)
    if data.columns.duplicated().any() or not set(required).issubset(data.columns):
        raise ValueError("Missing or duplicate required market columns.")
    if adjusted_column is not None and adjusted_column not in data.columns:
        raise ValueError("Missing required adjusted price column.")
    raw = data.reset_index(drop=True)
    fields = required + ([adjusted_column] if adjusted_column is not None else [])
    numeric = pd.DataFrame({field: pd.to_numeric(raw[field], errors="coerce") for field in fields})
    price_fields = [field for field in ("open", "high", "low", "close") if field in raw]
    # Only raw missing values count as blank; nonnumeric values must not be
    # converted into apparent placeholders. Optional adjusted prices matter.
    adj = next((c for c in ("adj_close", "adj close") if c in raw), None)
    if set(price_fields) == {"open", "high", "low", "close"} and "volume" in raw:
        blank = raw[price_fields].isna().all(axis=1) & (raw["volume"].isna() | pd.to_numeric(raw["volume"], errors="coerce").eq(0))
        if adj is not None:
            blank &= raw[adj].isna()
    else:
        blank = pd.Series(False, index=raw.index)
    finite = numeric.apply(lambda c: c.map(lambda x: pd.notna(x) and math.isfinite(x)))
    missing = raw[fields].isna()
    bad_numeric = ~finite & ~missing
    bad_value = pd.Series(False, index=raw.index)
    for field in fields:
        if field == "volume":
            bad_value |= numeric[field].lt(0)
        else:
            bad_value |= numeric[field].le(0)
    if all(c in numeric for c in ("open", "high", "low", "close")):
        bad_value |= numeric["high"].lt(numeric[["open", "low", "close"]].max(axis=1))
        bad_value |= numeric["low"].gt(numeric[["open", "high", "close"]].min(axis=1))
    closed = ~labels.isin(expected)
    invalid = missing.any(axis=1) | bad_numeric.any(axis=1) | bad_value
    drop = closed | blank.to_numpy(dtype=bool) | invalid.to_numpy(dtype=bool)
    issues = []
    # Construct evidence only for excluded rows, avoiding a per-row loop on
    # clean market data. Strings preserve source values and JSON compatibility.
    for i in drop.nonzero()[0]:
        day = labels[i]
        if closed[i]:
            code = "closed_blank" if blank.iloc[i] else "calendar_conflict"
        elif blank.iloc[i]:
            code = "blank_trading_row"
        elif missing.iloc[i].any():
            code = "partial_missing"
        elif bad_numeric.iloc[i].any():
            code = "invalid_numeric"
        else:
            code = "invalid_ohlcv"
        issues.append({"date": day, "code": code, "row_position": int(i),
                       "fields": [str(c) for c in fields if missing.at[i,c] or bad_numeric.at[i,c]],
                       "evidence": {str(c): str(v) for c,v in raw.iloc[i].items()},
                       "action": "excluded", "safe_to_isolate": True,
                       "requires_policy": code != "closed_blank"})
    return ~drop, issues


def attach_daily_issues(audit, issues):
    """Attach structured evidence and keep non-trading exclusions distinct."""
    audit["row_issues"] = deepcopy(issues)
    audit["policy_issue_count"] = sum(bool(i["requires_policy"]) for i in issues)
    audit["excluded_row_count"] = len(issues)
    for code, name in (("closed_blank", "closed_blank"),
                       ("calendar_conflict", "calendar_conflict"),
                       ("blank_trading_row", "blank_row")):
        dates = sorted(i["date"] for i in issues if i["code"] == code)
        audit[name + "_dates"] = dates
        audit[name + "_count"] = len(dates)
    audit["invalid_row_dates"] = sorted(i["date"] for i in issues
        if i["code"] in ("partial_missing", "invalid_numeric", "invalid_ohlcv"))
    audit["exclusions"] = tuple(
        f"{i['date']}: XTAI closed; zero-volume flat-price placeholder"
        if i["code"] == "legacy_sqlite_flat_placeholder"
        else f"{i['date']}: {i['code']}" for i in issues
    )
    audit["data_quality_status"] = "annotated" if issues or audit.get("missing_dates") else "clean"
    return audit


def needs_daily_policy(audit):
    return bool(audit.get("missing_dates") or audit.get("policy_issue_count"))


def apply_daily_missing_policy(audit, confirm_missing=None, *, strict_message=None):
    """Apply the selected policy after classification, never invent prices."""
    policy = validate_market_data_policy(audit["missing_data_policy"])
    if not needs_daily_policy(audit):
        return audit
    if policy == "strict":
        conflicts = audit.get("calendar_conflict_dates", [])
        if conflicts:
            raise ValueError(f"出現非預期日期：{conflicts}; calendar/provider conflict; evidence={audit.get('row_issues', [])!r}")
        invalid = audit.get("invalid_row_dates", [])
        if invalid:
            raise ValueError(f"行情資料不完整或無效：{invalid}; evidence={audit.get('row_issues', [])!r}")
        raise ValueError(strict_message or
                         f"Missing daily data for calendar sessions: {audit['missing_dates']}")
    if policy == "ask_each_time":
        if not callable(confirm_missing):
            raise ValueError("ask_each_time requires a confirmation callback.")
        audit["confirmation"] = confirm_missing(deepcopy(audit)) is True
        if not audit["confirmation"]:
            raise ValueError("Missing data was not approved.")
    return audit


def prepare_daily_backtest_bars(
    data: pd.DataFrame,
    calendar: dict,
    published_at_by_day: Mapping[str, object] | None = None,
    *,
    publication_source: str | None = None,
    availability_mode: str = "strict",
    delay_seconds: int | None = None,
) -> pd.DataFrame:
    """Prepare daily bars with explicit information-time semantics."""

    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a DataFrame.")

    missing = _REQUIRED.difference(data.columns)
    if missing:
        raise ValueError(
            f"Missing market columns: {sorted(missing)}"
        )

    if not isinstance(calendar, dict):
        raise TypeError("calendar must be a dictionary.")

    market = calendar.get("market")
    timezone = calendar.get("timezone")

    if not isinstance(market, str) or not market:
        raise ValueError("Calendar market is missing.")

    if not isinstance(timezone, str) or not timezone:
        raise ValueError("Calendar timezone is missing.")

    if availability_mode not in AVAILABILITY_MODES:
        raise ValueError(
            f"Unsupported availability mode: {availability_mode}"
        )

    if availability_mode == "strict":
        if not isinstance(published_at_by_day, Mapping):
            raise ValueError(
                "Strict mode requires publication timestamps."
            )

        if (
            not isinstance(publication_source, str)
            or not publication_source.strip()
        ):
            raise ValueError(
                "Strict mode requires a publication source."
            )

    else:
        if type(delay_seconds) is not int or delay_seconds < 0:
            raise ValueError(
                "Estimated mode requires a non-negative "
                "integer delay_seconds."
            )

    if data.empty:
        raise ValueError("Market data is empty.")

    if not data["interval"].eq("1d").all():
        raise ValueError("Only 1d market data is supported.")

    identifiers = data["instrument_id"].unique()

    if len(identifiers) != 1:
        raise ValueError("Exactly one instrument is required.")

    instrument = identifiers[0]

    if (
        not isinstance(instrument, str)
        or not instrument.startswith(market + ":")
    ):
        raise ValueError(
            "Instrument and calendar market do not match."
        )

    source_times = [
        _utc_timestamp(value, "source timestamp")
        for value in data["timestamp"]
    ]

    trading_dates = []

    for timestamp in source_times:
        local = timestamp.tz_convert(timezone)

        # Currently supported provider convention:
        # local midnight represents a daily date label.
        if local != local.normalize():
            raise ValueError(
                "Unsupported daily timestamp convention: "
                f"{timestamp.isoformat()}"
            )

        trading_dates.append(
            local.strftime("%Y-%m-%d")
        )

    if len(set(trading_dates)) != len(trading_dates):
        raise ValueError("Duplicate daily market dates.")

    resolved = {}

    for day in sorted(set(trading_dates)):
        status = get_day_status(calendar, day)

        if status != "trading":
            raise ValueError(
                f"Calendar date {day} is {status}."
            )

        sessions = get_trading_sessions(calendar, day)

        if not sessions:
            raise ValueError(
                f"No trading sessions on {day}."
            )

        boundaries = [
            (
                _utc_timestamp(
                    session["open"],
                    "session open",
                ),
                _utc_timestamp(
                    session["close"],
                    "session close",
                ),
            )
            for session in sessions
        ]

        opening = min(
            start for start, _ in boundaries
        )
        closing = max(
            end for _, end in boundaries
        )

        if opening >= closing:
            raise ValueError(
                f"Invalid session boundaries on {day}."
            )

        if availability_mode == "strict":
            if day not in published_at_by_day:
                raise ValueError(
                    "Missing verified information "
                    f"availability: {day}"
                )

            available = _utc_timestamp(
                published_at_by_day[day],
                "information availability",
            )

            basis = "provided"
            source = publication_source.strip()

        else:
            available = closing + pd.Timedelta(
                seconds=delay_seconds
            )

            basis = "estimated"
            source = (
                "calendar_close_plus_delay:"
                f"{delay_seconds}s"
            )

        if available < closing:
            raise ValueError(
                "Information availability precedes "
                f"market close: {day}"
            )

        resolved[day] = (
            opening,
            closing,
            available,
            basis,
            source,
        )

    output = data.copy()

    output["source_timestamp"] = pd.to_datetime(
        source_times,
        utc=True,
    )

    output["trading_date"] = trading_dates

    output["open_at"] = pd.to_datetime(
        [resolved[day][0] for day in trading_dates],
        utc=True,
    )

    output["timestamp"] = pd.to_datetime(
        [resolved[day][1] for day in trading_dates],
        utc=True,
    )

    output["available_at"] = pd.to_datetime(
        [resolved[day][2] for day in trading_dates],
        utc=True,
    )

    output["availability_basis"] = [
        resolved[day][3] for day in trading_dates
    ]

    output["availability_source"] = [
        resolved[day][4] for day in trading_dates
    ]

    return output.sort_values(
        "open_at"
    ).reset_index(drop=True)


def load_daily_backtest_bars(
    *,
    filename: str,
    instrument_id: str,
    source: str,
    batch_id: str,
    calendar: dict,
    published_at_by_day: Mapping[str, object] | None = None,
    publication_source: str | None = None,
    availability_mode: str = "strict",
    delay_seconds: int | None = None,
) -> pd.DataFrame:
    """Load one explicit database batch and prepare daily bars."""

    if not batch_id:
        raise ValueError(
            "An explicit batch_id is required."
        )

    data = query_market_data(
        instrument_id=instrument_id,
        source=source,
        filename=filename,
        batch_id=batch_id,
    )

    return prepare_daily_backtest_bars(
        data=data,
        calendar=calendar,
        published_at_by_day=published_at_by_day,
        publication_source=publication_source,
        availability_mode=availability_mode,
        delay_seconds=delay_seconds,
    )
