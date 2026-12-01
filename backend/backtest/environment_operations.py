"""Selective ENV edits; existing validation remains the single source of truth."""
from copy import deepcopy

FIELDS = {
    'market': ('資料來源／股票清單', ('source_mode','csv_filename','database_filename','batch_selection','instrument','instruments')),
    'strategies': ('策略與參數', ('strategies','strategy_key','parameter_specifications','parameter_sets')),
    'backend': ('各策略運算後端', ()),
    'dates': ('回測期間', ('filter_dates','start_date','end_date')),
    'cash': ('初始資金', ('initial_cash',)),
    'cost': ('交易成本', ('commission_rate','sell_tax_rate')),
    'policy': ('行情缺漏政策', ('missing_data_policy',)),
    'position': ('部位管理', ('position_management',)),
    'benchmark': ('比較基準', ('benchmark',)),
}


def merge_environment(target, source, selected):
    from backend.backtest.backtest_environment import create_environment
    result=deepcopy(target)
    target_backends={e['strategy_key']:e.get('backend','global') for e in target.get('strategies',[])}
    for field in selected:
        if field not in FIELDS: raise ValueError('未知的環境欄位：'+field)
        for key in FIELDS[field][1]:
            if key in source: result[key]=deepcopy(source[key])
            else: result.pop(key,None)
    if result.get('strategies') and not result.get('instruments'):
        result['instruments']=[result['instrument']]
    if result.get('instruments') and not result.get('strategies'):
        result['strategies']=[dict(strategy_key=result['strategy_key'],backend='global',parameter_specifications=result['parameter_specifications'],parameter_sets=result['parameter_sets'])]
    if 'strategies' in selected and 'backend' not in selected:
        for entry in result.get('strategies',[]):
            entry['backend']=target_backends.get(entry['strategy_key'],'global')
    if 'backend' in selected and 'strategies' not in selected:
        if not result.get('strategies'):
            raise ValueError('舊版 ENV 沒有各策略後端欄位；請先載入並另存新版。')
        backends={e['strategy_key']:e.get('backend','global') for e in source.get('strategies',[])}
        for entry in result['strategies']:
            if entry['strategy_key'] not in backends:
                raise ValueError('目前設定缺少策略：'+entry['strategy_key'])
            entry['backend']=backends[entry['strategy_key']]
    return create_environment(result)['parameters']


def difference_rows(environments):
    """Only differing top-level fields, with all names retained."""
    keys=sorted({k for env in environments for k in env})
    return [(k,[env.get(k) for env in environments]) for k in keys if any(env.get(k)!=environments[0].get(k) for env in environments[1:])]
