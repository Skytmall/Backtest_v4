"""Shared numeric series for charts and exports. Percent columns use percentage points."""
import numpy as np
import pandas as pd


def period_returns(daily, initial, freq):
    ends = daily.groupby(daily.index.to_period(freq)).last()
    # Do not silently attribute a multi-period gap to one period.
    ends = ends.reindex(pd.period_range(ends.index.min(), ends.index.max(), freq=freq)) if len(ends) else ends
    changes = ends.pct_change(fill_method=None)
    if len(changes): changes.iloc[0] = ends.iloc[0] / initial - 1 if initial > 0 else np.nan
    return (changes * 100).replace([np.inf, -np.inf], np.nan)


def histogram(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values): return pd.DataFrame(columns=['bin_left_pct','bin_right_pct','count'])
    counts, edges = np.histogram(values, bins='auto')
    return pd.DataFrame({'bin_left_pct':edges[:-1], 'bin_right_pct':edges[1:], 'count':counts})


def series_frame(series, name):
    return series.rename(name).rename_axis('date').reset_index()


def result_series(equity, initial, advanced, benchmark, key, window=60):
    from backend.backtest.benchmark_analysis import daily_equity, daily_benchmark
    if equity is None or equity.empty: return pd.DataFrame()
    daily = daily_equity(equity)
    hold = daily_benchmark(benchmark) if benchmark is not None and not benchmark.empty else None
    if key in ('equity','cumulative','excess','drawdown'):
        df = daily.rename('strategy').to_frame()
        if hold is not None: df['holding'] = hold.reindex(df.index)
        if key == 'excess':
            if hold is None: return pd.DataFrame()
            return series_frame((df.strategy-df.holding)/initial*100, 'excess_pct')
        if key == 'cumulative': df=(df/initial-1)*100
        if key == 'drawdown': df=(df/df.cummax().clip(lower=initial)-1)*100
        suffix = '_equity' if key == 'equity' else '_return_pct' if key == 'cumulative' else '_drawdown_pct'
        return df.add_suffix(suffix).rename_axis('date').reset_index()
    if key in ('monthly','annual'):
        v=period_returns(daily,initial,'M' if key=='monthly' else 'Y')
        if key=='monthly': return pd.DataFrame({'year':v.index.year,'month':v.index.month,'return_pct':v.to_numpy()})
        return pd.DataFrame({'year':v.index.year,'return_pct':v.to_numpy()})
    if key in ('trades','profit','trade_hist'):
        trades = (advanced or {}).get('closed_trades', [])
        vals = [float(t['profit' if key=='profit' else 'return_pct']) for t in trades]
        if key=='trade_hist': return histogram(vals)
        return pd.DataFrame({'trade_no':range(1,len(vals)+1),'profit' if key=='profit' else 'return_pct':vals})
    returns = daily.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).dropna()
    if key=='daily': return series_frame(returns*100,'return_pct')
    if key=='daily_hist': return histogram(returns*100)
    if key in ('volatility','sharpe'):
        roll=returns.rolling(window); sd=roll.std(ddof=1)
        out=series_frame(sd*np.sqrt(252)*100 if key=='volatility' else roll.mean()/sd.replace(0,np.nan)*np.sqrt(252),'volatility_pct' if key=='volatility' else 'sharpe')
        out['window']=window; return out
    if key=='invested' and 'cash' in equity:
        cash=pd.to_numeric(equity['cash']).to_numpy(dtype=float); nav=pd.to_numeric(equity['equity']).to_numpy(dtype=float)
        use=np.divide(cash,nav,out=np.full(len(nav),np.nan),where=nav>0)
        return pd.DataFrame({'as_of':pd.to_datetime(equity['as_of'],utc=True),'invested_pct':(1-use)*100})
    return pd.DataFrame()
