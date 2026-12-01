"""Weekly KD correctness and installed-backend acceptance (no network)."""
import numpy as np
import pandas as pd
from backend.strategies.kd_strategy import KDStrategy
from backend.strategies.kd_weekly_strategy import WeeklyKDStrategy, _expected_sessions
from backend.strategies.strategy_registry import create_strategy_with_parameters


def fixture():
    days = pd.DatetimeIndex(_expected_sessions('2024-01-01', '2024-10-01'))
    periods = days.to_period('W-SUN')
    # Repeated up/down moves at the week level; integer prices and spreads.
    levels = np.array([100, 90, 80, 70, 60, 70, 90, 120, 140, 130, 100, 70])
    unique = periods.unique()
    close = levels[unique.get_indexer(periods) % len(levels)]
    open_at = days.tz_localize('Asia/Taipei') + pd.Timedelta(hours=9)
    stamp = open_at + pd.Timedelta(hours=4, minutes=30)
    return pd.DataFrame(dict(instrument_id='TWSE:2330', interval='1d',
                             open_at=open_at, timestamp=stamp, available_at=stamp,
                             open=close, high=close+3, low=close-3, close=close,
                             volume=1000))


def normalized(frame):
    return frame.rename(columns={'open':'Open','high':'High','low':'Low','close':'Close'})


def test_weekly():
    source = fixture()
    f = normalized(source)
    params = dict(window=2, k_smooth=1, d_smooth=2, oversold=45, overbought=55)
    strategy = WeeklyKDStrategy(**params)
    assert create_strategy_with_parameters('kd_weekly', params).strategy.name.startswith('週KD')
    assert type(create_strategy_with_parameters('kd', params).strategy) is KDStrategy
    result = strategy.generate_indicators(f)
    dates = pd.DatetimeIndex(f.timestamp).tz_localize(None).normalize()
    periods = dates.to_period('W-SUN')
    # Exclude final unfinished week from the independently calculated reference.
    ends = pd.Series(dates, index=periods).groupby(level=0).max()
    sessions = pd.DatetimeIndex(_expected_sessions('2024-01-01','2024-10-07'))
    last = pd.Series(sessions, index=sessions.to_period('W-SUN')).groupby(level=0).max()
    full = ends.eq(last.reindex(ends.index))
    grouped = f.set_axis(periods).groupby(level=0).agg({'High':'max','Low':'min','Close':'last'})
    expected = KDStrategy(**params).generate_indicators(grouped.loc[full])
    for period, end in ends[full].items():
        i = np.flatnonzero(dates == end)[0]
        np.testing.assert_allclose(result.loc[i,['RSV','K','D']].to_numpy(dtype=float),
                                   expected.loc[period,['RSV','K','D']].to_numpy(dtype=float), equal_nan=True)
    # Every prefix must be exactly equal to the same part of full history.
    for n in range(1, len(f)+1):
        pd.testing.assert_frame_equal(strategy.generate_indicators(f.iloc[:n]), result.iloc[:n])
    signals = [i for i in range(len(f)) if strategy.check_entry_signal(result,i) or strategy.check_exit_signal(result,i,{})[0]]
    assert signals, 'Test must exercise actual crosses.'
    assert all(dates[i] == last[periods[i]] for i in signals)
    # Missing a middle session makes that whole week invalid; the next week
    # cannot calculate a two-week rolling RSV by skipping over the missing week.
    complete_weeks = list(ends[full].index)
    missing_week = next(w for w in complete_weeks[8:] if (periods == w).sum() >= 3)
    hole = np.flatnonzero(periods == missing_week)[1]
    broken = f.drop(index=hole)
    bad = strategy.generate_indicators(broken)
    close_index = np.flatnonzero(dates == last[missing_week])[0]
    assert pd.isna(bad.loc[close_index,'RSV'])
    next_week = complete_weeks[complete_weeks.index(missing_week)+1]
    next_index = np.flatnonzero(dates == last[next_week])[0]
    assert pd.isna(bad.loc[next_index,'RSV'])
    print('Weekly KD: reference, prefix causality, signal timing, holiday weeks, missing sessions PASS')


def test_backends():
    from backend.backtest.backtest_task import run_backtest_task
    from backend.backtest.numerical.numerical_strategy_adapter import supports_indicator_adapter, supports_zero_copy_indicator_adapter
    params = dict(window=2, k_smooth=1, d_smooth=2, oversold=45, overbought=55, quantity=100)
    strategy = create_strategy_with_parameters('kd_weekly', params)
    assert supports_indicator_adapter(strategy)
    assert not supports_zero_copy_indicator_adapter(strategy)
    frame = fixture()
    results = []
    for backend in ('python', 'numpy', 'numba'):
        _, result, err = run_backtest_task('TWSE:2330', frame, 'kd_weekly', params,
            dict(backend=backend, initial_cash='1000000', commission_rate='0.001425',
                 sell_tax_rate='0.003', result_mode='full', allow_backend_fallback=False,
                 verify_signals=True, legacy_full_result=True))
        assert err is None, (backend, err)
        results.append(result)
    ref = results[0]
    assert ref.fills, 'Expected real fills in reference fixture.'
    for result in results[1:]:
        assert len(ref.fills) == len(result.fills)
        for a,b in zip(ref.fills,result.fills):
            assert (a.action,a.quantity,a.filled_at)==(b.action,b.quantity,b.filled_at)
            np.testing.assert_allclose([float(a.price),float(a.fee),float(a.tax)],
                                       [float(b.price),float(b.fee),float(b.tax)], rtol=0,atol=0.011)
        assert ref.final_positions == result.final_positions
        assert abs(float(ref.final_cash)-float(result.final_cash)) <= 0.02
        np.testing.assert_array_equal(pd.to_datetime(ref.equity_curve['as_of'],utc=True),
                                      pd.to_datetime(result.equity_curve['as_of'],utc=True))
        np.testing.assert_allclose(ref.equity_curve['equity'].astype(float),
                                   result.equity_curve['equity'].astype(float),rtol=0,atol=0.02)
        for key in ('RSV','K','D'):
            np.testing.assert_allclose(ref.indicator_data[key],result.indicator_data[key],rtol=0,atol=1e-10,equal_nan=True)
    print('Weekly KD Python / Numerical Py / Numba end-to-end PASS')


if __name__ == '__main__':
    test_weekly()
    test_backends()
