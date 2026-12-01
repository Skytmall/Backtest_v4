"""Focused regression tests: partial predicates, environment edits, numeric labels."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from decimal import Decimal


def test_parameters():
    from backend.research.result_filter import matches_parameters, parameter_dict, parameter_sort
    a={'window':10,'k_smooth':3,'d_smooth':5}; b={'window':10,'k_smooth':4,'d_smooth':3}
    assert matches_parameters(a,{'window':'10','k_smooth':'','d_smooth':''})
    assert matches_parameters(b,{'window':'10','k_smooth':'','d_smooth':''})
    assert matches_parameters(a,{'window':'10.0','k_smooth':'3'})
    assert not matches_parameters(b,{'window':'10','k_smooth':'3'})
    assert matches_parameters(a,{'k_smooth':'3'}) and not matches_parameters(b,{'k_smooth':'3'})
    assert matches_parameters(a,{'unknown':' '}) and not matches_parameters(a,{'unknown':'0'})
    assert matches_parameters({'oversold':Decimal('20.00')},{'oversold':'20'})
    assert parameter_dict('{"window":10}')=={'window':10}
    assert sorted(['20','2','10'],key=parameter_sort)==['2','10','20']
    print('P09 repair independent parameter predicates PASS')


def _env():
    params={'quantity':100,'window':9,'k_smooth':3,'d_smooth':3,'oversold':20,'overbought':80}
    specs={k:{'mode':'fixed','fields':[str(v)]} for k,v in params.items()}
    return dict(source_mode='yfinance',csv_filename='',database_filename='',batch_selection=None,instrument='2330.TW',instruments=['2330.TW'],strategy_key='kd',parameter_specifications=specs,parameter_sets=[params],initial_cash='1000000',commission_rate='0.001425',sell_tax_rate='0.003',filter_dates=True,start_date='2016-01-01',end_date='2019-12-31',missing_data_policy='strict',strategies=[dict(strategy_key='kd',backend='numba',parameter_specifications=deepcopy(specs),parameter_sets=[deepcopy(params)])])


def test_environment():
    from backend.backtest.environment_operations import merge_environment, difference_rows
    from backend.backtest.backtest_environment import save_environment, load_environment
    target=_env(); source=deepcopy(target)
    source.update(start_date='2020-01-01',end_date='2022-12-31',initial_cash='2000000',instrument='2317.TW',instruments=['2317.TW','2330.TW'])
    source['strategies'][0]['backend']='numpy'
    source['strategies'][0]['parameter_sets'][0]['window']=10
    source['strategies'][0]['parameter_specifications']['window']['fields']=['10']
    saved=merge_environment(target,source,['strategies','cash'])
    assert saved['start_date']==target['start_date'] and saved['end_date']==target['end_date']
    assert saved['instruments']==target['instruments'] and saved['initial_cash']=='2000000'
    assert saved['strategies'][0]['backend']=='numba' and saved['parameter_sets'][0]['window']==10
    assert target['parameter_sets'][0]['window']==9
    saved=merge_environment(saved,source,['market','backend'])
    assert saved['instruments']==source['instruments'] and saved['instrument']=='2317.TW'
    assert saved['strategies'][0]['backend']=='numpy'
    assert saved['end_date']==target['end_date']
    assert {'initial_cash','instruments','strategies'}<={k for k,_ in difference_rows([target,saved])}
    with TemporaryDirectory() as folder:
        path=save_environment(Path(folder)/'group'/'test.json',saved)
        assert load_environment(path)==saved
    print('P09 repair selective ENV merge, immutable inputs and save/read PASS')


def test_labels():
    from backend.research.result_labels import display_name,unit_for
    from backend.research.result_xlsx import WorkbookStream
    from openpyxl import load_workbook
    import pandas as pd
    assert display_name('strategy_return_pct','zh')=='策略累積報酬率'
    assert display_name('strategy_return_pct','en')=='strategy_return_pct'
    assert display_name('param:window','both')=='RSV 回看期數 (window)'
    assert display_name('param:period','zh')=='計算期數'
    assert display_name('date','zh')=='日期'
    assert unit_for('excess_pct')==' 百分點'
    with TemporaryDirectory() as folder:
        path=Path(folder)/'test.xlsx'; writer=WorkbookStream(path,'zh',2)
        writer.append('cumulative',pd.DataFrame({'strategy_return_pct':[6.25],'holding_return_pct':[388.83],'excess_pct':[-382.58]})); writer.save()
        book=load_workbook(path,read_only=True,data_only=True); rows=list(book.active.iter_rows())
        assert rows[0][0].value=='策略累積報酬率'
        assert abs(rows[1][0].value-.0625)<1e-12 and rows[1][0].number_format=='0.00%'
        assert abs(rows[1][2].value+382.58)<1e-12 and '百分點' in rows[1][2].number_format
        book.close()
    print('P09 repair language mapping, native percentages and percentage points PASS')


if __name__=='__main__':
    test_parameters(); test_environment(); test_labels()
