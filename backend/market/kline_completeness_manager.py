"""Point-in-time K-line completeness and missing-window diagnostics."""
from __future__ import annotations

from enum import Enum
import pandas as pd

from backend.market.calendar_index import CalendarIndex
from backend.market.kline_aggregator import KLineAggregator
from backend.market.timeframe_interface import parse_timeframe, can_aggregate, TimeframeUnit

VERSION = "1.2.1"


class KLineStatus(str, Enum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    INCOMPLETE = "incomplete"
    UNKNOWN = "unknown"


class KLineCompletenessManager:
    def __init__(self, calendar: dict | CalendarIndex):

        self._calendar_index = (
            calendar
            if isinstance(calendar, CalendarIndex)
            else CalendarIndex(calendar)
        )

        self._timezone = self._calendar_index.timezone

        self._aggregator = KLineAggregator(
            self._timezone,
            self._calendar_index,
        )

        self._window_cache = {}

    @staticmethod
    def _to_utc(value):
        value = pd.Timestamp(value)
        if pd.isna(value):
            return pd.NaT
        if value.tzinfo is None:
            raise ValueError("Timezone-aware timestamps required.")
        return value.tz_convert("UTC")

    def _local_date(self, value):
        return self._to_utc(value).tz_convert(self._timezone).strftime("%Y-%m-%d")

    @staticmethod
    def _bounds(date, timeframe):
        date = pd.Timestamp(date).normalize()
        n, unit = timeframe.multiplier, timeframe.unit
        if unit in (TimeframeUnit.DAY, TimeframeUnit.WEEK):
            anchor = pd.Timestamp("1970-01-01" if unit == TimeframeUnit.DAY else "1970-01-05")
            width = n * (1 if unit == TimeframeUnit.DAY else 7)
            start = anchor + pd.Timedelta(days=((date - anchor).days // width) * width)
            return start, start + pd.Timedelta(days=width)
        months = n * {TimeframeUnit.MONTH: 1, TimeframeUnit.QUARTER: 3, TimeframeUnit.YEAR: 12}[unit]
        offset = (date.year - 1970) * 12 + date.month - 1
        start = pd.Timestamp("1970-01-01") + pd.DateOffset(months=(offset // months) * months)
        return start, start + pd.DateOffset(months=months)

    def _sessions(self, key):

        return self._calendar_index.get_sessions(key)

    def _trading_date(self, timestamp):

        return self._calendar_index.resolve_trading_date(
            timestamp
        )

    def _window_trading_date(self, start, end):

        session = self._calendar_index.find_window_session(
            start,
            end,
        )

        return session[0]

    def _build_windows(self, start, end, source):
        """Return expected source windows and unknown local dates for a target."""
        intraday_target = start.tzinfo is not None
        if intraday_target:
            dates = self._calendar_index.dates
        else:
            dates = pd.date_range(start, end, inclusive="left")
        windows, unknown, closes = {}, [], []
        for date in dates:
            key = pd.Timestamp(date).strftime("%Y-%m-%d")
            sessions = self._sessions(key)
            if sessions is None:
                if not intraday_target:
                    unknown.append(key)
                continue
            if not sessions:
                continue
            if source.is_intraday:
                step = pd.Timedelta(minutes=source.multiplier * (60 if source.unit == TimeframeUnit.HOUR else 1))
                for opening, closing in sessions:
                    cursor = opening
                    while cursor < closing:
                        stop = min(cursor + step, closing)
                        if not intraday_target or (cursor >= start and stop <= end):
                            windows[(cursor, stop)] = stop
                            closes.append(stop)
                        cursor = stop
            else:
                a, b = self._bounds(date, source)
                if a < start or b > end:
                    raise ValueError("Source window crosses target period boundary.")
                close = max(close for _, close in sessions)
                windows[(a, b)] = max(windows.get((a, b), close), close)
                closes.append(close)
        return windows, sorted(set(unknown)), closes

    def _windows(self, start, end, source):

        key = (start, end, source.code)

        if key not in self._window_cache:

            self._window_cache[key] = self._build_windows(
                start,
                end,
                source,
            )

        windows, unknown, closes = self._window_cache[key]

        return windows.copy(), list(unknown), list(closes)

    def prepare(self, data: pd.DataFrame, as_of, source_interval=None):
        """Validate and filter one source once for reuse across target queries."""
        if not isinstance(data, pd.DataFrame):
            raise TypeError("Input must be a DataFrame.")
        required = {"instrument_id", "timestamp", "available_at", "interval"}
        if not required.issubset(data.columns):
            raise ValueError(f"Missing columns: {required - set(data.columns)}")
        if data.columns.duplicated().any():
            raise ValueError("Duplicate column names.")
        if data["instrument_id"].isna().any() or data["instrument_id"].nunique() > 1:
            raise ValueError("Only one identified instrument is allowed.")
        codes = data["interval"].dropna().unique()
        if data["interval"].isna().any() or len(codes) > 1:
            raise ValueError("Mixed or missing source intervals.")
        if source_interval is None:
            if not len(codes):
                raise ValueError("source_interval is required for empty data.")
            source_interval = codes[0]
        source = parse_timeframe(source_interval)
        if len(codes) and codes[0] != source.code:
            raise ValueError("Source interval does not match data.")
        as_of = self._to_utc(as_of)
        if pd.isna(as_of):
            raise ValueError("Invalid as_of timestamp.")
        if source.code != "1d" and not {"period_start", "period_end"}.issubset(data.columns):
            raise ValueError("Explicit source period boundaries required.")
        daily_dates = {}

        if (
            source.code == "1d"
            and not (
                {"period_start", "period_end"}
                & set(data.columns)
            )
        ):
            eligible = (
                data["timestamp"].notna()
                & data["available_at"].notna()
            )

            if "status" in data.columns:
                eligible = (
                    eligible
                    & data["status"].eq("completed")
                )

            candidate_positions = [
                pos
                for pos, valid in enumerate(
                    eligible.to_numpy()
                )
                if valid
            ]

            if candidate_positions:
                timestamps = data.iloc[
                    candidate_positions
                ]["timestamp"]

                trading_dates = (
                    self._calendar_index
                    .resolve_trading_dates(timestamps)
                )

                daily_dates = dict(zip(
                    candidate_positions,
                    trading_dates,
                ))

        positions, actual = [], []
        for pos, (_, row) in enumerate(data.iterrows()):
            timestamp, available = self._to_utc(row["timestamp"]), self._to_utc(row["available_at"])
            if pd.isna(timestamp) or pd.isna(available):
                continue
            if "status" in data.columns and row["status"] != "completed":
                continue
            if source.code == "1d":
                if {"period_start", "period_end"}.issubset(data.columns):
                    start, end = pd.Timestamp(row["period_start"]), pd.Timestamp(row["period_end"])
                    if start.tzinfo is not None or end.tzinfo is not None or self._bounds(start, source) != (start, end):
                        raise ValueError("Invalid source calendar alignment.")
                elif {"period_start", "period_end"} & set(data.columns):
                    raise ValueError("Both source period boundaries are required.")
                else:
                    start = pd.Timestamp(daily_dates[pos])
                    end = start + pd.Timedelta(days=1)
            elif source.is_intraday:
                start, end = self._to_utc(row["period_start"]), self._to_utc(row["period_end"])
            else:
                start, end = pd.Timestamp(row["period_start"]), pd.Timestamp(row["period_end"])
                if start.tzinfo is not None or end.tzinfo is not None:
                    raise ValueError("Calendar boundaries must be local dates.")
                if self._bounds(start, source) != (start, end):
                    raise ValueError("Invalid source calendar alignment.")
            if pd.isna(start) or pd.isna(end) or end <= start:
                raise ValueError("Invalid source period.")
            local_timestamp = timestamp.tz_convert(self._timezone).tz_localize(None)
            if source.is_intraday:
                if not start <= timestamp < end:
                    raise ValueError("Timestamp outside source period.")
            elif not start <= local_timestamp < end:
                trading_date = pd.Timestamp(self._trading_date(timestamp))
                if not start <= trading_date < end:
                    raise ValueError("Timestamp outside source period.")
            if source.is_intraday:
                if available < end:
                    raise ValueError("Intraday bar available before period end.")
                if end > as_of:
                    continue
                trading_date = self._window_trading_date(start, end)
                day = pd.Timestamp(trading_date)
                expected, _, _ = self._windows(day, day + pd.Timedelta(days=1), source)
                if (start, end) not in expected:
                    raise ValueError("Intraday source window does not match a session.")
            else:
                expected, unknown, closes = self._windows(start, end, source)
                if unknown or not closes:
                    continue
                close = max(closes)
                if available < close:
                    raise ValueError("Calendar bar available before period close.")
                if close > as_of:
                    continue
            if timestamp > as_of or available > as_of:
                continue
            positions.append(pos)
            actual.append((start, end))
        if len(set(actual)) != len(actual):
            raise ValueError("Duplicate source windows.")
        ordered = sorted(actual)
        if any(ordered[i][0] < ordered[i-1][1] for i in range(1, len(ordered))):
            raise ValueError("Overlapping source windows.")
        return {"data": data.iloc[positions].copy(), "windows": set(actual), "source": source, "as_of": as_of}

    def _inspect_period(self, start, end, prepared):
        windows, unknown, closes = self._windows(start, end, prepared["source"])
        # A fully known period with no sessions has no expected market bar.
        if start.tzinfo is None and not closes and not unknown:
            return None
        actual = prepared["windows"] & windows.keys()
        elapsed = {window for window, close in windows.items() if close <= prepared["as_of"]}
        missing = sorted(elapsed - actual)
        period_close = max(closes) if closes and not unknown else None
        if unknown or not closes:
            status = KLineStatus.UNKNOWN
        elif prepared["as_of"] < period_close:
            status = KLineStatus.PARTIAL
        elif missing:
            status = KLineStatus.INCOMPLETE
        else:
            status = KLineStatus.COMPLETED
        return {"period_start": start, "period_end": end, "status": status.value,
                "is_completed": status == KLineStatus.COMPLETED,
                "expected_count": len(windows) if not unknown else None,
                "elapsed_count": len(elapsed), "source_count": len(actual),
                "missing_count": len(missing),
                "missing_dates": sorted({self._window_trading_date(a, b) if a.tzinfo is not None else a.strftime("%Y-%m-%d") for a, b in missing}),
                "missing_periods": [{"period_start": a, "period_end": b} for a, b in missing],
                "unknown_dates": unknown, "period_close": period_close}

    def diagnose_period(self, data, start, end, as_of, source_interval=None):
        """Return None for a fully known, closed-only calendar period."""
        prepared = self.prepare(data, as_of, source_interval)
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        if pd.isna(start) or pd.isna(end) or end <= start or (start.tzinfo is None) != (end.tzinfo is None):
            raise ValueError("Invalid target period boundaries.")
        if start.tzinfo is not None:
            start, end = self._to_utc(start), self._to_utc(end)
        return self._inspect_period(start, end, prepared)

    def diagnose(self, prepared, interval):
        target = parse_timeframe(interval)
        source = prepared["source"]
        if not can_aggregate(source.code, target.code):
            raise ValueError(f"Incompatible intervals: {source.code} -> {target.code}")
        keys = self._calendar_index.dates
        end_date = prepared["as_of"].tz_convert(self._timezone).tz_localize(None).normalize()
        # An empty calendar provides no earlier coverage boundary; the query
        # date itself is still known to be uncovered.
        first = pd.Timestamp(keys[0]) if keys else end_date
        last = max(pd.Timestamp(keys[-1]), end_date) if keys else end_date
        periods = set()
        for date in pd.date_range(first, last):
            if target.is_intraday:
                sessions = self._sessions(date.strftime("%Y-%m-%d"))
                if sessions is None:
                    # A missing calendar day cannot define session-aligned windows.
                    continue
                step = pd.Timedelta(minutes=target.multiplier * (60 if target.unit == TimeframeUnit.HOUR else 1))
                for opening, closing in sessions:
                    cursor = opening
                    while cursor < closing and cursor <= prepared["as_of"]:
                        stop = min(cursor + step, closing)
                        periods.add((cursor, stop))
                        cursor = stop
            else:
                sessions = self._sessions(date.strftime("%Y-%m-%d"))
                if date <= end_date or (sessions and sessions[0][0] <= prepared["as_of"]):
                    periods.add(self._bounds(date, target))
        diagnostics = (self._inspect_period(a, b, prepared) for a, b in sorted(periods))
        return [item for item in diagnostics if item is not None]

    def get_bars(self, data, interval, as_of, completed_only=True, source_interval=None, _prepared=None):
        if type(completed_only) is not bool:
            raise TypeError("completed_only must be a boolean.")
        prepared = _prepared if _prepared is not None else self.prepare(data, as_of, source_interval)
        diagnostics = self.diagnose(prepared, interval)
        visible = prepared["data"]
        # The aggregator's optional calendar supplies session alignment.
        if visible.empty:
            columns = list(visible.columns)
            for column in ("period_start", "period_end", "source_count"):
                if column not in columns:
                    columns.append(column)
            bars = pd.DataFrame(columns=columns)
        else:
            bars = self._aggregator.aggregate(visible, interval)
        lookup = {(item["period_start"], item["period_end"]): item for item in diagnostics}
        metadata = [lookup.get((row["period_start"], row["period_end"])) for _, row in bars.iterrows()]
        if any(item is None for item in metadata):
            raise ValueError("Aggregated period is outside the diagnostic calendar.")
        extra = [key for key in (metadata[0] if metadata else {"status": None, "is_completed": None, "expected_count": None, "elapsed_count": None, "missing_count": None, "missing_dates": None, "missing_periods": None, "unknown_dates": None, "period_close": None}) if key not in bars.columns and key not in ("period_start", "period_end")]
        for key in extra:
            bars[key] = [item[key] for item in metadata]
        if completed_only:
            bars = bars.loc[bars["status"].eq("completed")]
        bars = bars.reset_index(drop=True)
        days = self._calendar_index.dates
        today = prepared["as_of"].tz_convert(self._timezone).strftime("%Y-%m-%d")
        unknown_dates = []
        if not days:
            unknown_dates = [today]
        elif min(days) <= today:
            unknown_dates = [day.strftime("%Y-%m-%d") for day in
                             pd.date_range(min(days), today)
                             if self._sessions(day.strftime("%Y-%m-%d")) is None]
        bars.attrs["timeframe_diagnostics"] = {"source_interval": prepared["source"].code, "target_interval": parse_timeframe(interval).code, "as_of": prepared["as_of"], "calendar_start": min(days, default=None), "calendar_end": max(days, default=None), "unknown_dates": unknown_dates, "periods": diagnostics}
        return bars


def get_kline_completeness_manager_info():
    """取得完整性管理器的版本與支援功能。

    @debug
    """
    return {"module": "kline_completeness_manager", "version": VERSION,
            "supported_status": [s.value for s in KLineStatus], "availability_filter": True,
            "empty_period_diagnostics": True, "completed_only_default": True,
            "shared_calendar_index": True, "expected_window_cache": True, "cache": False}
