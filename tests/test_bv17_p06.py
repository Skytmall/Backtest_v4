"""P06 smoke tests. Database test exercises populated full-result details."""
from types import SimpleNamespace as S
import numpy as np
import pandas as pd
from backend.backtest.benchmark_analysis import buy_and_hold, benchmark_metrics, relative_metrics, hold_key
from backend.backtest.position_management import effective_controls, normalize_position_management


def test_basic():
    t = pd.date_range('2025-01-01', periods=4, tz='UTC')
    bars = pd.DataFrame({'timestamp': t, 'open': [10., 11., 12., 9.], 'close': [11., 12., 9., 13.]})
    hold = buy_and_hold(bars, '1000', '.01')
    np.testing.assert_allclose(hold.close, np.array([11, 12, 9, 13])*99+.1)
    assert hold.shares.eq(99).all()
    assert abs(benchmark_metrics(hold)['total_return_pct']-28.71)<1e-10
    eq = pd.DataFrame({'as_of': t, 'equity': hold.close})
    assert abs(relative_metrics(eq, hold)['excess_return_pct'])<1e-10
    assert hold_key('A') != hold_key('B')
    fixed = S(position_override_sides=None, parameters=[S(key='quantity')])
    auto = S(position_override_sides=(), parameters=[S(key='quantity')])
    partial = S(position_override_sides=('buy',), parameters=[])
    assert effective_controls(fixed, None)['sizing_mode'] == 0
    assert normalize_position_management({'enabled': False, 'buy_pct':'25', 'sell_pct':'100'})['mode'] == 'ratio'
    controls = effective_controls(fixed, {'enabled':True,'mode':'ratio','buy_pct':'25','basis':'initial'})
    assert controls['buy_cash_ratio'] == .25 and controls['sizing_basis']==1
    assert effective_controls(fixed, {'enabled':True,'mode':'quantity','quantity':'100'})['sizing_value']==100
    assert effective_controls(fixed, {'enabled':True,'mode':'amount','amount':'1000'})['sizing_mode']==3
    assert effective_controls(auto, {'enabled':True,'mode':'quantity'})['sizing_mode']==0
    assert not effective_controls(partial, {'enabled':True,'mode':'amount'})['sizing_sell']
    print('P06 benchmark and sizing configuration PASS')


def test_database():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from decimal import Decimal
    from backend.backtest.backtest_runner import BacktestSummary
    from backend.backtest.numerical.numerical_full_result import NumericalFullResult
    from backend.backtest.numerical.numerical_portfolio import ACTION_BUY, ACTION_SELL, STATUS_INSUFFICIENT_CASH
    from backend.backtest.indicator_snapshot import snapshot, timestamp_ns
    from backend.research.batch_duckdb import write_database, read_database, restore_result, read_market
    t = pd.date_range('2025-01-01', periods=5, tz='UTC')
    ts = timestamp_ns(t)
    summary = BacktestSummary(performance={'equity_points':5,'fill_count':2,'total_return_pct':Decimal('0.25')}, final_cash=Decimal('1002.50'), final_positions={}, order_count=4, fill_count=2, rejection_count=1, pending_order_count=1)
    details = {
        'order_meta':np.array([[1,ts[0],ACTION_BUY],[2,ts[1],ACTION_SELL],[3,ts[2],ACTION_BUY],[4,ts[4],ACTION_BUY]],dtype=np.int64),
        'order_quantities':np.array([10.,10.,1000.,5.]),
        'fill_meta':np.array([[1,ts[1],ACTION_BUY],[2,ts[2],ACTION_SELL]],dtype=np.int64),
        'fill_values':np.array([[10.,10.,.5,0.],[10.,10.35,.5,0.]]),
        'rejection_meta':np.array([[3,ts[3],STATUS_INSUFFICIENT_CASH]],dtype=np.int64),
        'pending_order_ids':np.array([4],dtype=np.int64),
        'equity_times':ts,
        'equity_values':np.array([[1000,1000],[899.5,999.5],[1002.5,1002.5],[1002.5,1002.5],[1002.5,1002.5]],dtype=float),
    }
    indicators=snapshot({'K':np.array([np.nan,23.4,25.,78.9,10.])},ts,ts)
    full=NumericalFullResult(instrument_id='TEST',terminal_open_at=int(ts[-1]),summary=summary,details=details,indicator_data=indicators)
    legacy=full.to_backtest_result()
    bars=pd.DataFrame({'timestamp':t,'open':[10.,11.,12.,9.,13.],'close':[11.,12.,9.,13.,14.]})
    hold=buy_and_hold(bars,1000,.01)
    meta={'environment':{'instrument':'TEST','initial_cash':'1000','commission_rate':'.01'},'run_id':'test-p06','audits':{'TEST':{'missing_dates':[]}}}
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'results.duckdb'; csv=Path(tmp)/'results.csv'
        pd.DataFrame({'task_id':['n','l','s'],'metric':[1.,2.,3.]}).to_csv(csv,index=False)
        write_database(path,csv,meta,[S(task_id=k,success=True,result=v) for k,v in [('n',full),('l',legacy),('s',summary)]],['metric'],{'TEST':bars,hold_key('TEST'):hold})
        csv.unlink() # prove the database is self-contained
        table,loaded=read_database(path)
        assert loaded==meta and len(table)==3
        restored=restore_result(path,'n'); restored_legacy=restore_result(path,'l')
        for key in details: np.testing.assert_array_equal(restored.get_detail(key),full.get_detail(key))
        for obj,original in ((restored,full),(restored_legacy,legacy)):
            for field in ('orders','fills','rejections','pending_orders','final_cash','final_positions'):
                assert getattr(obj,field)==getattr(original,field),field
            for col in ('cash','equity'):
                assert obj.equity_curve[col].tolist()==original.equity_curve[col].tolist(),col
            np.testing.assert_array_equal(timestamp_ns(obj.equity_curve['as_of']),timestamp_ns(original.equity_curve['as_of']))
            for key in indicators: np.testing.assert_array_equal(obj.indicator_data[key],indicators[key])
        assert restore_result(path,'s')==summary
        saved=read_market(path,'TEST'); np.testing.assert_array_equal(saved['close'],bars['close']); np.testing.assert_array_equal(timestamp_ns(saved.timestamp),ts)
        saved_hold=read_market(path,hold_key('TEST')); np.testing.assert_allclose(saved_hold.close,hold.close,rtol=0,atol=0)
        assert benchmark_metrics(saved_hold)==benchmark_metrics(hold)
    print('P06 DuckDB standalone populated FULL / Legacy / SUMMARY roundtrip PASS')
