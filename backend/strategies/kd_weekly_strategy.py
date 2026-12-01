"""KD using completed TWSE weekly OHLC bars, aligned to daily decisions.

The original daily KD uses SMA smoothing. Reuse it without changing its
formulas or crossover rules. A week is available only on its final scheduled
session, and only when every scheduled daily bar is present. Daily execution
and valuation are untouched.
"""
from functools import lru_cache

import pandas as pd

from backend.market.calendar_providers.exchange_provider import fetch_market_calendar
from backend.strategies.kd_strategy import KDStrategy


@lru_cache(maxsize=64)
def _expected_sessions(start, end):
    calendar = fetch_market_calendar("TWSE", "XTAI", start, end)
    return tuple(day for day, record in calendar["days"].items()
                 if record["status"] == "trading")


class WeeklyKDStrategy(KDStrategy):
    def generate_factor_requests(self, factors):
        # Read immutable snapshot metadata only; no history DataFrame copy.
        # The existing engine owns the cache and its capacity/locking policy.
        with factors._history_lock:
            units = getattr(factors, '_weekly_kd_units', None)
            if units is None:
                history = factors._history
                if 'instrument_id' in history and not history['instrument_id'].astype(str).str.startswith('TWSE:').all():
                    raise ValueError('週 KD 目前僅支援 TWSE 日線。')
                if 'interval' in history and not history['interval'].eq('1d').all():
                    raise ValueError('週 KD 必須使用日線行情。')
                t, a = history['timestamp'].dtype, history['available_at'].dtype
                if not isinstance(t, pd.DatetimeTZDtype) or not isinstance(a, pd.DatetimeTZDtype):
                    raise ValueError('週 KD 需要有效的含時區行情時間。')
                units = (t.unit, a.unit)
                factors._weekly_kd_units = units
        dates = {key: factors.field(key) for key in ('timestamp','available_at')}
        units = {'unit': units[0], 'available_unit': units[1]}
        name = 'weekly_kd_snapshot'
        index = factors.factor(name, dates, {'kind':'index', **units})
        source = {**dates, **{key:factors.field(key) for key in ('high','low','close')}}
        bars = {key:factors.factor(name, source, {'kind':key, **units}) for key in ('high','low','close')}
        rsv = factors.factor(name, {'week_index':index, **bars}, {'kind':'rsv','period':self.window})
        k = factors.factor(name, {'week_index':index,'value':rsv}, {'kind':'sma','period':self.k_smooth})
        d = factors.factor(name, {'week_index':index,'value':k}, {'kind':'sma','period':self.d_smooth})
        return {'RSV':rsv,'K':k,'D':d}

    def generate_cached_indicators(self, df, factors):
        result = df.copy()
        for name, request in self.generate_factor_requests(factors).items():
            result[name] = factors.evaluate(request)
        return result

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "週" + self.name

    def generate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        if df.empty:
            for column in ("RSV", "K", "D"):
                result[column] = float("nan")
            return result
        if "instrument_id" in df and not df["instrument_id"].astype(str).str.startswith("TWSE:").all():
            raise ValueError("週 KD 目前僅支援 TWSE 日線。")
        if "interval" in df and not df["interval"].eq("1d").all():
            raise ValueError("週 KD 必須使用日線行情。")
        if "timestamp" not in df or "available_at" not in df:
            raise ValueError("週 KD 需要行情時間與資訊可用時間。")
        times = pd.DatetimeIndex(df["timestamp"])
        published = pd.DatetimeIndex(df["available_at"])
        if times.tz is None or published.tz is None or times.hasnans or published.hasnans:
            raise ValueError("週 KD 需要有效的含時區行情時間。")
        if (not times.is_monotonic_increasing or not published.is_monotonic_increasing
                or (published < times).any()):
            raise ValueError("週 KD 需要按時間順序發布的日線。")
        days = times.tz_convert("Asia/Taipei").tz_localize(None).normalize()
        if days.has_duplicates:
            raise ValueError("週 KD 日線日期重複。")
        periods = days.to_period("W-SUN")
        start = periods[0].start_time.date().isoformat()
        end = (periods[-1].end_time.normalize() + pd.Timedelta(days=1)).date().isoformat()
        expected = pd.DatetimeIndex(_expected_sessions(start, end))
        if not days.isin(expected).all():
            raise ValueError("週 KD 行情含非交易日。")
        expected_periods = expected.to_period("W-SUN")
        expected_table = pd.DataFrame({"day": expected}, index=expected_periods)
        expected_group = expected_table.groupby(level=0, sort=True)
        counts = expected_group.size()
        completion = expected_group["day"].max()

        source = df[["High", "Low", "Close"]].apply(pd.to_numeric, errors="raise")
        source = source.set_axis(periods)
        group = source.groupby(level=0, sort=True)
        weekly = group.agg({"High": "max", "Low": "min", "Close": "last"}).reindex(counts.index)
        # Missing sessions (including a partial first/last week) invalidate
        # that weekly bar. Never silently aggregate a partial price range.
        complete = group.size().reindex(counts.index, fill_value=0).eq(counts)
        complete &= group.count().reindex(counts.index, fill_value=0).eq(counts, axis=0).all(axis=1)
        weekly.loc[~complete, :] = float("nan")
        weekly = super().generate_indicators(weekly)
        weekly.index = pd.DatetimeIndex(completion)
        # Reindex rather than ffill() on values: an invalid completed week
        # must invalidate the carried indicator until the next valid value.
        aligned = weekly[["RSV", "K", "D"]].reindex(days, method="ffill")
        for column in aligned:
            result[column] = aligned[column].to_numpy()
        return result
