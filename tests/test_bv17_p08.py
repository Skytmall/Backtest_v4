"""P08 focused tests. GUI acceptance is separate."""
import json
import tempfile
from pathlib import Path
from datetime import date, timedelta
import numpy as np
import pandas as pd
from backend.research import advanced_statistics as a


def sample():
    rows=[]
    for run in ['P1','P2']:
        for symbol in ['TWSE:2330','TWSE:2317']:
            for k in (5,9,20):
                rows.append(dict(run_id=run,task_id=f'{run}-{symbol}-{k}',instrument=symbol,strategy='kd',backend='numba',status='completed',parameters=json.dumps({'lookback':k,'quantity':100}),period=run,**{'param:lookback':k},cagr_pct=float(k)+(1 if symbol=='TWSE:2330' else 0)+(2 if run=='P2' else 0)))
    return pd.DataFrame(rows)


def test_stats():
    f=sample()
    m,n,work=a.group_matrix(f,'param:lookback','run_id','cagr_pct','mean')
    assert m.loc['P1',5]==5.5 and m.loc['P2',20]==22.5 and n.loc['P1',5]==2
    assert len(a.common_runs(f))==12
    assert len(a.common_runs(f.iloc[:-1]))==10
    assert a.common_runs(f,['P1','P2','P3']).empty
    assert a.aggregate(pd.Series([1,2,np.nan]),'count')==2
    assert a.aggregate(pd.Series([-1,1,np.nan]),'positive')==50
    matrix,counts=a.group_series(f,'run_id','cagr_pct',['instrument','strategy','parameters','backend'])
    assert len(matrix)==6 and (matrix.P2-matrix.P1==2).all()
    for method in ('pearson','spearman','kendall'):
        r,p,n=a.correlation(matrix.P1,matrix.P2,method)
        assert abs(r-1)<1e-10 and p<.01 and n==6
    r,p,n=a.correlation_matrix(matrix)
    assert n.loc['P1','P2']==6 and r.loc['P2','P1']>0.999
    r,p,n=a.correlation([1,1,1],[1,2,3]); assert np.isnan(r) and n==3
    pairs=a.paired_variables(f,'param:lookback','cagr_pct'); assert len(pairs)==12
    print('P08 group statistics, matched correlations and matrix PASS')


def test_periods_selection():
    parts=a.periods('2020-01-01','2020-01-10',count=3,full=True)
    assert len(parts)==4 and parts[0]['role']=='full'
    days=[]
    for p in parts[1:]:
        x,y=date.fromisoformat(p['start']),date.fromisoformat(p['end']); days += [x+timedelta(days=i) for i in range((y-x).days+1)]
    assert days==[date(2020,1,1)+timedelta(days=i) for i in range(10)]
    assert a.periods('2020-01-01','2020-01-10',mode='is_oos')[1]['start']=='2020-01-08'
    assert a.periods('2020-01-01','2020-01-10',cuts=['2020-01-04'])[0]['end']=='2020-01-03'
    folds=a.periods('2016-01-01','2025-12-31',mode='walk',is_months=36,oos_months=12,step_months=12)
    assert len(folds)==14 and folds[0]['end']<'2019-01-01' and folds[1]['start']=='2019-01-01'
    f=sample().query("run_id == 'P1'").copy()
    env={'source_mode':'yfinance','instrument':'2330.TW','instruments':['2330.TW','2317.TW'],'strategy_key':'kd','parameter_sets':[{'lookback':k,'quantity':100} for k in (5,9,20)]}
    selected,scores=a.select_parameters(f,env,'cagr_pct','top_n',1)
    assert selected=={'kd':[a.canonical({'lookback':20,'quantity':100})]}
    assert list(scores['kd'].values())[0]['sample_count']==2
    entry={'strategy_key':'kd','parameter_sets':env['parameter_sets'],'backend':'numba'}
    assert a.filter_entries([entry],selected)[0]['parameter_sets']==[{'lookback':20,'quantity':100}]
    # Newly listed or unavailable IS stock: common available works; strict does not.
    f=f.loc[f.instrument.eq('TWSE:2330')]
    selected,scores=a.select_parameters(f,env,'cagr_pct','top_n',1,sample='common_available')
    assert list(scores['kd'].values())[0]['sample_count']==1
    try: a.select_parameters(f,env,'cagr_pct','top_n',1,sample='all_requested')
    except ValueError: pass
    else: raise AssertionError('strict sample policy not enforced')
    # A non-Cartesian locked set is passed verbatim, not regenerated from fields.
    entry['parameter_sets'] += [{'lookback':20,'quantity':200}]
    locked={'kd':[a.canonical(entry['parameter_sets'][0]),a.canonical(entry['parameter_sets'][-1])]}
    assert a.filter_entries([entry],locked)[0]['parameter_sets']==[entry['parameter_sets'][0],entry['parameter_sets'][-1]]
    print('P08 calendar splits, independent folds, IS-only selection and exact OOS locking PASS')


def test_segments():
    f=pd.DataFrame({'as_of':pd.to_datetime(['2020-01-01 06:00Z','2020-01-02 06:00Z','2020-01-03 06:00Z','2020-01-06 06:00Z']),'equity':[100,110,99,108.9]})
    nav=a.daily_nav(f); m=a.segment_metrics(nav,'2020-01-03','2020-01-06',100)
    assert m['observations']==2 and abs(m['total_return_pct']+1)<1e-9 and abs(m['max_drawdown_pct']+10)<1e-9
    other=a.daily_nav(f.iloc[[0,2,3]])
    matched=a.matched_daily_returns(nav,other)
    assert list(matched.index)==[date(2020,1,6)]
    data=sample().assign(study_id='S',study_execution='R',study_fold=1)
    data['study_role']=data.run_id.map({'P1':'is','P2':'oos'}); data['study_period']=data.study_role
    data=data.loc[~(data.study_role.eq('oos') & data['param:lookback'].ne(20))]
    pairs,summary=a.matched_study(data)
    assert len(pairs)==2 and (pairs['OOS-IS']==2).all() and summary.matched_n.iloc[0]==2
    assert len(a.study_summary(data))==2
    print('P08 segment NAV and locked IS/OOS result pairing PASS')


def test_database():
    """Run on the actual project environment (duckdb + full backend installed)."""
    import duckdb
    from backend.research.batch_duckdb import read_equity, read_holding_returns
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'p08.duckdb'
        c=duckdb.connect(str(path)); c.execute('CREATE TABLE result_objects(task_id VARCHAR, kind VARCHAR, payload VARCHAR)')
        c.execute("INSERT INTO result_objects VALUES ('N','numerical_full','{}'), ('S','summary','{}')")
        c.execute('INSERT INTO result_objects VALUES (?, ?, ?)', ['L','legacy_full',json.dumps({'equity_curve':[{'as_of':'2020-01-01T06:00:00+00:00','equity':'100'}]})])
        c.execute('CREATE TABLE detail_equity_times(task_id VARCHAR,row_no BIGINT,v0 BIGINT)')
        c.execute('CREATE TABLE detail_equity_values(task_id VARCHAR,row_no BIGINT,v0 DOUBLE,v1 DOUBLE)')
        c.execute('INSERT INTO detail_equity_times VALUES (?,0,?),(?,1,?)',['N',1577858400000000000,'N',1577944800000000000])
        c.execute("INSERT INTO detail_equity_values VALUES ('N',0,0,100),('N',1,0,110)")
        c.execute('CREATE TABLE market_index(instrument VARCHAR, table_name VARCHAR)'); c.execute("INSERT INTO market_index VALUES ('__hold__:TWSE:2330','market_0')")
        c.execute('CREATE TABLE market_0(close DOUBLE, initial_cash DOUBLE)'); c.execute('INSERT INTO market_0 VALUES (100,100),(120,100)'); c.close()
        assert list(read_equity(path,'N').equity)==[100,110]
        assert float(read_equity(path,'L').equity.iloc[0])==100
        try: read_equity(path,'S')
        except ValueError: pass
        else: raise AssertionError('SUMMARY fabricated detail')
        assert abs(read_holding_returns(path)['TWSE:2330']-20)<1e-9
    print('P08 targeted DuckDB reads PASS')


if __name__=='__main__':
    test_stats(); test_periods_selection(); test_segments(); test_database()
