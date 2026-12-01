"""P09 values, month boundaries, workbook readback, and metadata-only access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import math
import pandas as pd
import numpy as np


def test_series():
    from backend.research.result_series import result_series, period_returns, histogram
    nav=pd.DataFrame({'as_of':pd.to_datetime(['2024-10-31 05:30Z','2024-11-29 05:30Z','2024-12-31 05:30Z','2025-02-28 05:30Z']), 'equity':[100,108,110,120],'cash':[100,50,20,60]})
    hold=pd.DataFrame({'trading_date':['2024-10-31','2024-11-29','2024-12-31','2025-02-28'],'close':[100,110,125,130],'initial_cash':[100]*4})
    m=result_series(nav,100,{},hold,'monthly')
    assert len(m)==5 and abs(m.iloc[1].return_pct-8)<1e-9
    assert math.isnan(m.iloc[3].return_pct) and math.isnan(m.iloc[4].return_pct)
    c=result_series(nav,100,{},hold,'cumulative'); assert abs(c.strategy_return_pct.iloc[-1]-20)<1e-9
    d=result_series(nav,100,{},hold,'excess'); assert abs(d.excess_pct.iloc[-1]+10)<1e-9
    assert histogram([1,2,3,float('nan')])['count'].sum()==3
    assert result_series(nav,100,{},hold,'invested').invested_pct.iloc[-1]==50
    assert result_series(nav,100,{},None,'excess').empty
    print('P09 monthly, benchmark, distribution and position series PASS')


def test_xlsx():
    from backend.research.result_xlsx import WorkbookStream,detail_tables,METRIC_FIELDS
    from openpyxl import load_workbook
    from types import SimpleNamespace
    with TemporaryDirectory() as folder:
        path=Path(folder)/'values.xlsx'
        out=WorkbookStream(path,'both',2,max_rows=3)
        frame=pd.DataFrame({'task_id':['=1+1','0002','0003'],'total_return_pct':[8.23456789,np.nan,-1.2],'completed_trades':[1,2,3]})
        out.append('metrics',frame); out.save()
        book=load_workbook(path,data_only=False,read_only=True)
        assert len(book.sheetnames)==2
        a=list(book[book.sheetnames[0]].iter_rows()); assert a[1][0].data_type=='s' and a[1][0].value=='=1+1'
        assert abs(a[1][1].value-.0823456789)<1e-12 and a[1][1].number_format=='0.00%'
        assert a[2][1].value is None and a[2][0].value=='0002'
        assert list(book[book.sheetnames[1]].values)[1][0]=='0003'
        book.close()
        row={'run_id':'r','task_id':'t','instrument':'X','parameters':'{"quantity":100}', 'status':'completed','total_return_pct':10}
        nav=pd.DataFrame({'as_of':pd.to_datetime(['2024-01-31 05:30Z','2024-02-29 05:30Z','2024-03-29 05:30Z']), 'equity':[100,110,108]})
        data=dict(detail_tables(row,SimpleNamespace(equity_curve=nav),None,None,{'initial_cash':100},{},['metrics','monthly','indicators'],60))
        assert data['metrics'].iloc[0]['param:quantity']==100
        assert abs(data['monthly'].iloc[1].return_pct-10)<1e-9
        assert data['notes'].iloc[0].table=='indicators'
    print('P09 XLSX numeric types, percentages, overflow split, missing values and shared series PASS')


def test_database_metadata():
    import duckdb,json
    from backend.research.batch_duckdb import read_metadata
    with TemporaryDirectory() as folder:
        path=Path(folder)/'r.duckdb'; con=duckdb.connect(str(path)); con.execute('create table run_metadata(schema_version integer,payload varchar)'); con.execute('insert into run_metadata values (2,?)',[json.dumps({'environment':{'initial_cash':100}})]); con.close()
        assert read_metadata(path)['environment']['initial_cash']==100
    print('P09 metadata-only DuckDB PASS')
