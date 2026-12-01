"""Completed-week KD factors. Outputs aligned to daily snapshots."""
import numpy as np
import pandas as pd
from backend.factors.factor_interface import Factor
from backend.strategies.kd_weekly_strategy import _expected_sessions


def _layout(data, p):
    times = pd.DatetimeIndex(pd.to_datetime(data['timestamp'], unit=p['unit'], utc=True))
    published = pd.DatetimeIndex(pd.to_datetime(data['available_at'], unit=p['available_unit'], utc=True))
    if times.hasnans or published.hasnans or not times.is_monotonic_increasing or not published.is_monotonic_increasing or (published < times).any():
        raise ValueError('Invalid weekly KD publication timestamps')
    days = times.tz_convert('Asia/Taipei').tz_localize(None).normalize()
    if days.has_duplicates:
        raise ValueError('Duplicate weekly KD dates')
    periods = days.to_period('W-SUN')
    start = periods[0].start_time.date().isoformat()
    end = (periods[-1].end_time.normalize() + pd.Timedelta(days=1)).date().isoformat()
    expected = pd.DatetimeIndex(_expected_sessions(start, end))
    if not days.isin(expected).all():
        raise ValueError('Weekly KD includes non-session dates')
    groups = pd.Series(expected, index=expected.to_period('W-SUN')).groupby(level=0, sort=True)
    counts, completion = groups.size(), pd.DatetimeIndex(groups.max())
    ids = completion.searchsorted(days, side='right') - 1
    return periods, counts, ids


def _expand(values, ids):
    out = np.full(len(ids), np.nan)
    valid = ids >= 0
    out[valid] = np.asarray(values, dtype=np.float64)[ids[valid]]
    return out


def _collapse(values, ids):
    # A missing entire week has no observed row: insert NaN, never skip it.
    out = np.full(int(ids[-1])+1, np.nan)
    ends = np.flatnonzero(np.r_[ids[1:] != ids[:-1], True] & (ids >= 0))
    out[ids[ends]] = np.asarray(values, dtype=np.float64)[ends]
    return pd.Series(out, dtype=np.float64)


class WeeklyKDFactor(Factor):
    name = 'weekly_kd_snapshot'
    version = '1.0.0'
    description = 'Completed weekly OHLC and KD, aligned to daily rows'
    required_columns = ()

    def normalize_parameters(self, parameters):
        p = dict(parameters)
        kind = p.get('kind')
        if kind in ('index', 'high', 'low', 'close'):
            if set(p) != {'kind','unit','available_unit'} or any(p[k] not in ('s','ms','us','ns') for k in ('unit','available_unit')):
                raise ValueError('Invalid weekly time unit')
        elif kind in ('rsv','sma'):
            if set(p) != {'kind','period'} or type(p['period']) is not int or p['period'] < 1:
                raise ValueError('Invalid weekly period')
        else:
            raise ValueError('Unknown weekly KD factor')
        return p

    def required_history(self, parameters):
        return None

    def calculate(self, data, parameters):
        kind = parameters['kind']
        if kind in ('index','high','low','close'):
            periods, counts, ids = _layout(data, parameters)
            if kind == 'index':
                return pd.Series(ids, index=data.index, dtype=np.int64)
            source = data[['high','low','close']].set_axis(periods)
            group = source.groupby(level=0, sort=True)
            weekly = group.agg({'high':'max','low':'min','close':'last'}).reindex(counts.index)
            complete = group.size().reindex(counts.index, fill_value=0).eq(counts)
            complete &= group.count().reindex(counts.index, fill_value=0).eq(counts, axis=0).all(axis=1)
            weekly.loc[~complete,:] = np.nan
            values = _expand(weekly[kind], ids)
        else:
            ids = data['week_index'].to_numpy(dtype=np.int64)
            period = parameters['period']
            if kind == 'rsv':
                high = _collapse(data['high'], ids).rolling(period, min_periods=period).max()
                low = _collapse(data['low'], ids).rolling(period, min_periods=period).min()
                close = _collapse(data['close'], ids)
                values = ((close-low)/(high-low).replace(0,np.nan)*100).clip(0,100)
            else:
                values = _collapse(data['value'], ids).rolling(period,min_periods=period).mean()
            values = _expand(values, ids)
        return pd.Series(values, index=data.index)
