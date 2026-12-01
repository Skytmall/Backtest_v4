"""Exploratory group statistics, matched correlations, and chronological study plans.
No strategy execution or GUI dependencies. Missing values are never filled with zero.
"""
from copy import deepcopy
from datetime import date, timedelta
import json
import math

import numpy as np
import pandas as pd

GROUP_METHODS = ('mean', 'median', 'std', 'var', 'min', 'max', 'count', 'iqr', 'quantile', 'positive')
PAIR_KEYS = ('instrument', 'strategy', 'parameters', 'backend', 'period')


def canonical(value):
    if isinstance(value, str):
        value = json.loads(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str, separators=(',', ':'))


def numeric(values):
    return pd.to_numeric(values, errors='coerce').replace([np.inf, -np.inf], np.nan)


def common_runs(frame, run_ids=None):
    """Intersection of successful complete task identities, across selected runs."""
    keys = ['instrument', 'strategy', 'parameters', 'backend']
    if frame.empty:
        return frame.copy()
    runs = len(set(run_ids)) if run_ids is not None else frame['run_id'].nunique()
    work = frame.copy()
    work['parameters'] = work['parameters'].map(canonical)
    n = work.groupby(keys, dropna=False)['run_id'].transform('nunique')
    return frame.loc[n.eq(runs)].copy()


def aggregate(values, method, q=.5):
    a = numeric(values).dropna()
    if method == 'count':
        return len(a)
    if a.empty:
        return np.nan
    if method == 'positive':
        return 100 * a.gt(0).mean()
    if method == 'iqr':
        return a.quantile(.75) - a.quantile(.25)
    if method == 'quantile':
        if not 0 <= q <= 1:
            raise ValueError('百分位數超出範圍')
        return a.quantile(q)
    if method not in GROUP_METHODS:
        raise ValueError('未知統計方法')
    return getattr(a, method)()


def group_matrix(frame, x, y, metric, method='median', q=.5):
    if x == y or metric not in frame or x not in frame or (y and y not in frame):
        raise ValueError('請選擇有效且不同的分組欄位')
    if method not in GROUP_METHODS:
        raise ValueError('未知統計方法')
    cols = list(dict.fromkeys([x] + ([y] if y else []) + [metric]))
    f = frame[cols].copy().dropna(subset=[x] + ([y] if y else []))
    if f.empty:
        raise ValueError('沒有有效的分組資料')
    if x == metric or y == metric:
        raise ValueError('分組欄位不得與統計數值相同')
    f[metric] = numeric(f[metric])
    if not y:
        y = '__overall__'
        f[y] = '整體'
    groups = f.groupby([y, x], observed=True, sort=True)[metric]
    values = groups.agg(lambda a: aggregate(a, method, q)).unstack(x)
    counts = groups.count().unstack(x).reindex(index=values.index, columns=values.columns)
    return values, counts, f


def paired_variables(frame, x, y):
    if x == y:
        raise ValueError('請選擇兩個不同數值變數')
    a = pd.DataFrame({'X': numeric(frame[x]), 'Y': numeric(frame[y])}, index=frame.index)
    return a.dropna()


def group_series(frame, dimension, metric, keys, method='mean'):
    """One value per explicit sample identity and group. No positional pairing."""
    if dimension in keys or metric in keys or metric == dimension or not keys or len(set(keys)) != len(keys):
        raise ValueError('請指定不同於比較維度的配對欄位')
    cols = list(dict.fromkeys([*keys, dimension, metric]))
    if any(c not in frame for c in cols):
        raise ValueError('缺少配對欄位')
    f = frame[cols].dropna(subset=[*keys, dimension]).copy()
    if 'parameters' in f:
        f['parameters'] = f['parameters'].map(canonical)
    f[metric] = numeric(f[metric])
    grouped = f.groupby([*keys, dimension], observed=True, sort=True)[metric]
    values = grouped.agg(lambda a: aggregate(a, method)).unstack(dimension)
    counts = grouped.count().unstack(dimension)
    return values, counts


def correlation(a, b, method='spearman'):
    from scipy import stats
    f = pd.DataFrame({'x': numeric(pd.Series(a)), 'y': numeric(pd.Series(b))}).dropna()
    n = len(f)
    if n < 3 or f.x.nunique() < 2 or f.y.nunique() < 2:
        return np.nan, np.nan, n
    fn = {'pearson': stats.pearsonr, 'spearman': stats.spearmanr, 'kendall': stats.kendalltau}[method]
    r, p = fn(f.x.to_numpy(), f.y.to_numpy())
    return float(r), float(p), n


def correlation_matrix(frame, method='spearman'):
    cols = list(frame.columns)
    r = pd.DataFrame(np.nan, index=cols, columns=cols)
    p = r.copy()
    n = r.copy()
    for i, x in enumerate(cols):
        for y in cols[i:]:
            value, probability, count = correlation(frame[x], frame[y], method)
            for out, v in ((r, value), (p, probability), (n, count)):
                out.loc[x, y] = out.loc[y, x] = v
    return r, p, n


def periods(start, end, mode='split', count=3, ratio=70, cuts=(), is_months=36, oos_months=12, step_months=12, full=False):
    """Inclusive calendar dates; adjacent periods never overlap within a fold."""
    start, end = date.fromisoformat(str(start)), date.fromisoformat(str(end))
    total = (end - start).days + 1
    if total < 2:
        raise ValueError('期間至少需要兩天')
    result = []
    def add(name, role, a, b, fold=0):
        if a > b or a < start or b > end:
            raise ValueError('無效分割期間')
        result.append(dict(name=name, role=role, start=a.isoformat(), end=b.isoformat(), fold=fold))
    if full and mode == 'split':
        add('Full', 'full', start, end)
    if mode == 'split':
        if cuts:
            boundaries = [start, *sorted(date.fromisoformat(str(v)) for v in cuts), end + timedelta(days=1)]
            if len(set(boundaries)) != len(boundaries) or boundaries[0] != start or boundaries[-1] != end + timedelta(days=1):
                raise ValueError('分割點必須互異且位於研究期間內（子期首日）')
        else:
            if not 2 <= count <= total:
                raise ValueError('分割數量無效')
            boundaries = [start + timedelta(days=i*total//count) for i in range(count+1)]
        for i, (a,b) in enumerate(zip(boundaries, boundaries[1:]), 1):
            add(f'P{i}', 'period', a, b-timedelta(days=1), i)
    elif mode == 'is_oos':
        if not 0 < ratio < 100:
            raise ValueError('IS 比例無效')
        split = start + timedelta(days=int(total * ratio / 100))
        add('IS', 'is', start, split-timedelta(days=1), 1)
        add('OOS', 'oos', split, end, 1)
    elif mode == 'walk':
        if min(is_months, oos_months, step_months) < 1:
            raise ValueError('滾動長度必須為正整數')
        if step_months < oos_months:
            raise ValueError('移動步距不得短於 OOS，避免樣本外重疊')
        i = 0
        while True:
            a = (pd.Timestamp(start) + pd.DateOffset(months=i*step_months)).date()
            b = (pd.Timestamp(a) + pd.DateOffset(months=is_months)).date()
            c = (pd.Timestamp(b) + pd.DateOffset(months=oos_months)).date()
            if c-timedelta(days=1) > end:
                break
            i += 1
            add(f'W{i}_IS', 'is', a, b-timedelta(days=1), i)
            add(f'W{i}_OOS', 'oos', b, c-timedelta(days=1), i)
        if not i:
            raise ValueError('期間不足以形成完整滾動視窗')
    else:
        raise ValueError('未知時間測試模式')
    return result


def environment_for_period(env, period):
    result = deepcopy(env)
    result.update(filter_dates=True, start_date=period['start'], end_date=period['end'])
    return result


def select_parameters(frame, env, metric, mode, value, ascending=False, sample='common_available'):
    """IS only: rank complete parameter sets per strategy on all requested stocks.
    By default compare parameter sets on the common valid IS stocks, not later OOS data.
    """
    if metric not in frame:
        raise ValueError('IS 缺少排名指標')
    f = frame.loc[frame['status'].eq('completed')].copy()
    f['parameters'] = f['parameters'].map(canonical)
    f[metric] = numeric(f[metric])
    f = f.dropna(subset=[metric])
    symbols = env.get('instruments') or [env['instrument']]
    expected = {'TWSE:' + s[:-3] if env.get('source_mode') == 'yfinance' and s.endswith('.TW') else s for s in symbols}
    entries = env.get('strategies') or [dict(strategy_key=env['strategy_key'], parameter_sets=env['parameter_sets'])]
    selected = {}
    scores = {}
    for entry in entries:
        key = entry['strategy_key']
        allowed = {canonical(p): p for p in entry['parameter_sets']}
        sub = f.loc[f.strategy.eq(key) & f.parameters.isin(allowed) & f.instrument.isin(expected)]
        # Reject ambiguous duplicate IS results instead of ranking a repeated observation.
        if sub.duplicated(['instrument','parameters']).any():
            raise ValueError('IS 內有重複股票／參數組合')
        if sample == 'all_requested':
            stocks = expected
        elif sample == 'common_available':
            # A stock is common only if every original candidate has a finite IS value.
            stocks = set(sub.groupby('instrument')['parameters'].nunique().loc[lambda n: n.eq(len(allowed))].index)
        elif sample == 'available':
            stocks = None
        else:
            raise ValueError('未知 IS 樣本規則')
        if stocks is not None:
            if not stocks:
                continue
            sub = sub.loc[sub.instrument.isin(stocks)]
        grouped = sub.groupby('parameters')[metric].agg(['mean','count'])
        if stocks is not None:
            grouped = grouped.loc[grouped['count'].eq(len(stocks))]
        grouped = grouped.sort_index().sort_values('mean', ascending=ascending, kind='stable')
        if mode == 'top_n':
            if value < 1 or int(value) != value: raise ValueError('前 N 組必須為正整數')
            ranked = grouped.head(int(value))
        elif mode == 'top_pct':
            if not 0 < value <= 100: raise ValueError('前 N% 範圍錯誤')
            ranked = grouped.head(math.ceil(len(grouped)*value/100))
        elif mode == 'threshold':
            ranked = grouped.loc[grouped['mean'].le(value) if ascending else grouped['mean'].ge(value)]
        else:
            raise ValueError('未知 IS 篩選方式')
        if len(ranked):
            selected[key] = list(ranked.index)
            scores[key] = {k: {'mean':float(row['mean']),'sample_count':int(row['count'])} for k,row in ranked.iterrows()}
    if not selected:
        raise ValueError('IS 沒有符合樣本與排名條件的參數；不執行 OOS')
    return selected, scores


def filter_entries(entries, selected):
    out = []
    for entry in entries:
        keep = set(selected.get(entry['strategy_key'], []))
        rows = [p for p in entry['parameter_sets'] if canonical(p) in keep]
        if rows:
            out.append({**entry, 'parameter_sets': rows})
    if not out:
        raise ValueError('鎖定參數不在原始 ENV 中')
    return out


def daily_nav(equity):
    dates = pd.to_datetime(equity['as_of'], utc=True).dt.tz_convert('Asia/Taipei').dt.date
    v = numeric(equity['equity'])
    return pd.Series(v.to_numpy(), index=pd.Index(dates, name='date')).dropna().groupby(level=0).last().sort_index()


def daily_returns(equity):
    return daily_nav(equity).pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).dropna()


def segment_metrics(nav, start, end, initial=None):
    """Mark-to-market segment: retain actual previous closing NAV/positions.
    No trades, missing prices, or returns fabricated; no independent rerun implied.
    """
    a,b = date.fromisoformat(start),date.fromisoformat(end)
    part = nav.loc[(nav.index>=a)&(nav.index<=b)]
    previous = nav.loc[nav.index<a]
    base = float(previous.iloc[-1]) if len(previous) else (float(initial) if initial is not None else np.nan)
    if part.empty or not np.isfinite(base) or base<=0:
        return {'observations':len(part),'total_return_pct':np.nan,'max_drawdown_pct':np.nan,'cagr_pct':np.nan,'sharpe':np.nan}
    vals=np.r_[base,part.to_numpy(float)]
    returns=pd.Series(vals).pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).dropna()
    std=returns.std()
    days=(part.index[-1]-(previous.index[-1] if len(previous) else a)).days
    return {'observations':len(part),'total_return_pct':(vals[-1]/base-1)*100,
            'max_drawdown_pct':float(np.min(vals/np.maximum.accumulate(vals)-1)*100),
            'cagr_pct':((vals[-1]/base)**(365.25/days)-1)*100 if days>0 and vals[-1]>0 else np.nan,
            'sharpe':float(returns.mean()/std*np.sqrt(252)) if len(returns)>1 and std>0 else np.nan}


def matched_daily_returns(a, b):
    """Only pair returns with both the same start and end observed valuation dates."""
    def with_start(nav, suffix):
        f = pd.DataFrame({suffix: nav.pct_change(fill_method=None), 'previous': pd.Series(nav.index, index=nav.index).shift()})
        return f.reset_index().rename(columns={'index':'date'})
    a, b = with_start(a, 'X'), with_start(b, 'Y')
    pair = a.merge(b,on=['date','previous'],how='inner').set_index('date')
    return pair[['X','Y']].replace([np.inf,-np.inf],np.nan).dropna()


def study_summary(frame, metrics=('total_return_pct','cagr_pct','max_drawdown_pct','sharpe','excess_return_pct')):
    keys=['study_id','study_execution','study_period','study_role','study_fold','run_id']
    if 'study_execution' not in frame: frame=frame.assign(study_execution='')
    f=frame.loc[frame['study_id'].fillna('').astype(str).ne('')].copy()
    rows=[]
    for ident,g in f.groupby(keys,dropna=False,sort=False):
        out=dict(zip(keys,ident)); out['total']=len(g); out['success']=int(g.status.eq('completed').sum())
        valid=g.loc[g.status.eq('completed')]
        for metric in metrics:
            if metric not in valid: continue
            a=numeric(valid[metric]); out[metric+' valid']=int(a.count())
            for method in ('mean','median','std','min','max','positive'):
                out[metric+' '+method]=aggregate(a,method)
        rows.append(out)
    return pd.DataFrame(rows)


def matched_study(frame, metric='cagr_pct'):
    """Only compare selected OOS observations with their exact IS task identity.
    The rank correlation is conditional on selection, not all original candidates.
    """
    keys=['study_id','study_execution','study_fold','instrument','strategy','parameters','backend']
    if 'study_execution' not in frame: frame=frame.assign(study_execution='')
    f=frame.loc[frame.status.eq('completed') & frame.study_role.isin(['is','oos'])].copy()
    f['parameters']=f['parameters'].map(canonical); f[metric]=numeric(f[metric])
    a=f.loc[f.study_role.eq('is'),keys+['run_id',metric]].rename(columns={metric:'IS','run_id':'IS_run'})
    b=f.loc[f.study_role.eq('oos'),keys+['run_id',metric]].rename(columns={metric:'OOS','run_id':'OOS_run'})
    if a.duplicated(keys).any() or b.duplicated(keys).any():
        raise ValueError('同一研究輪次有重複 IS／OOS 樣本；請選定一次研究執行。')
    pairs=a.merge(b,on=keys,how='inner',validate='one_to_one').dropna(subset=['IS','OOS'])
    pairs['OOS-IS']=pairs.OOS-pairs.IS
    results=[]
    for ident,g in pairs.groupby(['study_id','study_execution','study_fold','strategy'],sort=False):
        r,p,n=correlation(g.IS,g.OOS,'spearman')
        results.append(dict(study_id=ident[0],study_execution=ident[1],study_fold=ident[2],strategy=ident[3],matched_n=n,IS_mean=g.IS.mean(),OOS_mean=g.OOS.mean(),difference_mean=g['OOS-IS'].mean(),difference_median=g['OOS-IS'].median(),OOS_positive_pct=g.OOS.gt(0).mean()*100,selected_spearman=r))
    return pairs,pd.DataFrame(results)
