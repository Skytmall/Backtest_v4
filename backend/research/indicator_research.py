"""Daily indicator observations for offline research, not trading signals."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from backend.settings.app_settings import DEFAULTS, validate_research_excel_options

EXCEL_ROWS = 1048575  # header occupies one row
EXCEL_COLUMNS = 16384


def parse_periods(text):
    """Positive integers, or inclusive start:end[:step] ranges."""
    values = set()
    for token in re.split(r'[,;，；\s]+', text.strip()):
        if not token:
            continue
        parts = token.split(':')
        if not all(p.isdigit() and int(p) > 0 for p in parts):
            raise ValueError(f'不合法的期間：{token}')
        nums = list(map(int, parts))
        if len(nums) == 1:
            values.add(nums[0])
        elif len(nums) in (2, 3) and nums[0] <= nums[1]:
            step = nums[2] if len(nums) == 3 else 1
            if (nums[1]-nums[0])//step+1 > EXCEL_COLUMNS:
                raise ValueError('期間數量超過 Excel 欄位限制')
            values.update(range(nums[0], nums[1]+1, step))
        else:
            raise ValueError(f'不合法的期間範圍：{token}')
        if len(values) > EXCEL_COLUMNS:
            raise ValueError('期間數量超過 Excel 欄位限制')
    if not values:
        raise ValueError('至少輸入一個正整數期間')
    return tuple(sorted(values))


def parse_symbols(text):
    result = []
    for token in re.split(r'[,;，；\s]+', text.strip().upper()):
        if not token:
            continue
        if token.isdigit():
            token += '.TW'
        if not re.fullmatch(r'[0-9]{4,6}\.TW', token):
            raise ValueError(f'不合法的 TWSE 股票代號：{token}')
        if token not in result:
            result.append(token)
    if not result:
        raise ValueError('至少輸入一檔股票')
    return result


def _rsv_loop(high, low, close, period):
    out = np.full(len(close), np.nan)
    for i in range(period-1, len(close)):
        hi = -np.inf
        lo = np.inf
        valid = True
        for j in range(i-period+1, i+1):
            if not np.isfinite(high[j]) or not np.isfinite(low[j]):
                valid = False
                break
            hi = max(hi, high[j])
            lo = min(lo, low[j])
        if valid and hi > lo and np.isfinite(close[i]):
            out[i] = min(100.0, max(0.0, (close[i]-lo)/(hi-lo)*100.0))
    return out


def _forward_loop(close, period):
    out = np.full(len(close), np.nan)
    for i in range(len(close)-period):
        valid = True
        for j in range(i, i+period+1):
            if not np.isfinite(close[j]) or close[j] <= 0:
                valid = False
                break
        if valid:
            out[i] = close[i+period]/close[i]-1.0
    return out


# Explicit implementations; never silently change a selected backend.
_JIT = None


def _kernels(backend):
    global _JIT
    if backend == 'python':
        return _rsv_loop, _forward_loop
    if backend == 'numba':
        if _JIT is None:
            from numba import njit
            _JIT = (njit(cache=True, nogil=True)(_rsv_loop),
                    njit(cache=True, nogil=True)(_forward_loop))
        return _JIT
    if backend == 'numpy':
        return _rsv_numpy, _forward_numpy
    raise ValueError(f'研究匯出不支援後端：{backend}')


def _rsv_numpy(high, low, close, period):
    # Rolling extrema use pandas' compiled numerical window implementation.
    hi = pd.Series(high).rolling(period, min_periods=period).max().to_numpy()
    lo = pd.Series(low).rolling(period, min_periods=period).min().to_numpy()
    out = np.full(len(close), np.nan)
    np.divide(close-lo, hi-lo, out=out, where=(hi > lo))
    return np.clip(out*100, 0, 100)


def _forward_numpy(close, period):
    out = np.full(len(close), np.nan)
    if period >= len(close):
        return out
    bad = ~np.isfinite(close) | (close <= 0)
    prefix = np.r_[0, np.cumsum(bad)]
    valid = prefix[period+1:] == prefix[:-(period+1)]
    np.divide(close[period:], close[:-period], out=out[:-period], where=valid)
    out[:-period][valid] -= 1.0
    return out


def build_observations(symbol, snapshot, audit, periods, horizons, basis, include_ohlcv, backend):
    """Keep observed dates; use missing expected sessions as NaN barriers."""
    frame = snapshot.copy()
    frame.index = pd.Index(frame['trading_date'].astype(str), name='Date')
    if frame.empty or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError('行情日期為空、重複或未排序')
    observed = frame.index
    dates = observed.union(pd.Index(audit['missing_dates'], dtype=str)).sort_values()
    padded = frame.reindex(dates)
    raw = padded[['open','high','low','close']].to_numpy(dtype=np.float64)
    if basis == 'adjusted':
        adjusted = padded['adj_close'].to_numpy(dtype=np.float64)
        factor = adjusted / raw[:, 3]
        if not np.isfinite(factor[dates.isin(observed)]).all() or np.any(factor[dates.isin(observed)] <= 0):
            raise ValueError('還原價格比例無效')
        prices = raw * factor[:, None]
    elif basis == 'raw':
        prices = raw
    else:
        raise ValueError('不支援價格基礎')
    rsv, forward = _kernels(backend)
    columns = {'Symbol': symbol, 'Close': prices[:,3]}
    if include_ohlcv:
        columns.update(Open=prices[:,0], High=prices[:,1], Low=prices[:,2], Volume=padded['volume'].to_numpy())
    for n in periods:
        columns[f'RSV_{n}'] = rsv(prices[:,1], prices[:,2], prices[:,3], n)
    for n in horizons:
        columns[f'Forward_{n}D'] = forward(prices[:,3], n)
    result = pd.DataFrame(columns, index=dates).loc[observed].reset_index()
    result.rename(columns={result.columns[0]: 'Date'}, inplace=True)
    research_cols = [f'RSV_{n}' for n in periods]+[f'Forward_{n}D' for n in horizons]
    result['CommonValid'] = result[research_cols].notna().all(axis=1)
    return result


def research_task(symbol, snapshot, audit, periods, horizons, basis, include_ohlcv, backend, error_policy):
    try:
        frame = build_observations(symbol, snapshot, audit, periods, horizons, basis, include_ohlcv, backend)
        return {'symbol': symbol, 'frame': frame, 'audit': audit, 'error': ''}
    except (ValueError, KeyError, ArithmeticError) as exc:
        if error_policy == 'strict':
            raise
        return {'symbol': symbol, 'frame': None, 'audit': audit, 'error': f'{type(exc).__name__}: {exc}'}


def run_indicator_research(symbols, start, end, periods, horizons, basis, include_ohlcv, settings, directory, progress=None, phase=None, *, confirm_missing=None, policy_source="explicit", formula_specs=None, update_target=None, update_sheets=(), values_only=False):
    from backend.computing.computing_engine import ComputingEngine
    from backend.computing.computing_profile import create_computing_profile
    from backend.computing.backend_registry import BackendRegistry
    from backend.market.yfinance_backtest import download_twse_snapshot, YFinanceDataError
    from backend.market.provider_cache import cache_options
    options = cache_options(settings)

    excel_options = _excel_options(settings.get('indicator_research'))
    if values_only and (formula_specs is None or update_target is not None):
        raise ValueError('純數值模式僅支援新建公式研究 XLSX')
    if update_target is not None and formula_specs is None:
        raise ValueError("更新既有 XLSX 僅支援公式研究模式")
    if formula_specs is not None:
        validate_formula_specs(formula_specs)
        periods, horizons, include_ohlcv = (), (), True
    if start > end:
        raise ValueError('開始日期不得晚於結束日期')
    if settings['market']['default_interval'] != '1d':
        raise ValueError('研究匯出目前只支援日線')
    if len(periods)+len(horizons)+(8 if include_ohlcv else 4) > EXCEL_COLUMNS:
        raise ValueError('超過 Excel 欄位限制')
    from backend.settings.app_settings import validate_market_data_policy
    missing_policy = validate_market_data_policy(settings['market']['missing_data_policy'])
    error_policy = settings['task_queue']['error_policy']
    computing = settings['computing']
    backend = computing['backend']
    registry = BackendRegistry()
    registry.discover()
    if not registry.check_availability(backend):
        raise RuntimeError(f'運算後端不可用：{backend}')
    if backend not in ('python','numpy','numba'):
        raise ValueError(f'研究匯出不支援後端：{backend}')
    mode = computing['execution_mode']
    profile = create_computing_profile(backend=backend, execution=mode,
        max_workers=1 if mode == 'sequential' else computing['max_workers'],
        batch_size=computing['batch_size'])
    tasks, records = [], []
    total = len(symbols)
    with ComputingEngine(profile, registry=registry) as engine:
        for i, symbol in enumerate(symbols):
            if phase:
                phase(f'下載及驗證行情 {i+1}/{total}：{symbol}')
            try:
                snapshot, audit = download_twse_snapshot(symbol, start, end,
                    missing_data_policy=missing_policy, include_adjusted_close=(basis == 'adjusted'),
                    confirm_missing=confirm_missing, policy_source=policy_source, **options)
                tasks.append((symbol, snapshot, audit, periods, horizons, basis, include_ohlcv, backend, error_policy))
            except YFinanceDataError as exc:
                if error_policy == 'strict':
                    raise
                records.append({'symbol':symbol, 'frame':None, 'audit':{'missing_data_policy':missing_policy, 'policy_source':policy_source}, 'error':str(exc)})
            if progress:
                progress(i+1, 2*total)
        if tasks:
            if phase:
                phase('計算每日指標與遠期報酬……')
            report = engine.execute_tasks(research_task, tasks,
                progress_callback=lambda done, count: progress(total+len(records)+done,2*total) if progress else None,
                batch_size=computing['batch_size'])
            records.extend(report['results'])
    by_symbol = {r['symbol']: r for r in records}
    ordered = [by_symbol[s] for s in symbols]
    if phase:
        phase('寫入研究資料 XLSX……')
    metadata = {'requested_start':start.isoformat(),
        'requested_end':end.isoformat(), 'rsv_periods':list(periods), 'forward_periods':list(horizons),
        'price_basis':basis, 'source':'yfinance', 'missing_data_policy':missing_policy,
        'error_policy':error_policy, 'policy_source':policy_source, 'computing':profile.to_dict(),
        'implementation':{'python':'python_loop','numpy':'pandas_rolling_numpy','numba':'numba_jit'}[backend],
        'return_unit':'decimal','rsv_unit':'0_to_100', 'missing_window_rule':'any missing expected session invalidates window',
        'volume_basis':'provider_reported_unadjusted', 'common_valid_rule':'all requested RSV and forward columns finite'}
    metadata.update(excel_language=excel_options[0], excel_decimal_places=excel_options[1])
    if formula_specs is None:
        result = save_export(ordered, directory, metadata)
    else:
        metadata['implementation'] = 'excel_formulas_pending_recalculation'
        result = save_formula_export(ordered, directory, metadata, formula_specs, values_only=values_only, phase=phase)
        if update_target is not None:
            from backend.research.xlsx_safe_update import update_existing
            result.update(update_existing(update_target, Path(result["directory"]) / "research_data.xlsx", update_sheets, result))
    if progress:
        progress(2*total,2*total)
    return result


def save_export(records, directory, metadata):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / ('indicator_research_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    stage = Path(tempfile.mkdtemp(prefix='.research-', dir=root))
    options = _excel_options(metadata)
    files, audits, failures = [], [], []
    rows = common = 0
    try:
        for record in records:
            frame = record['frame']
            audit = {'symbol':record['symbol'],'audit':record['audit'],'error':record['error']}
            if frame is None:
                failures.append({'Symbol':record['symbol'],'Error':record['error']})
                audits.append(audit)
                continue
            audit.update(rows=len(frame),common_valid=int(frame['CommonValid'].sum()))
            audits.append(audit)
            rows += len(frame)
            common += audit['common_valid']
            path = stage / f'research_data_{len(files)+1:04d}.xlsx'
            write_table_xlsx(frame, path, excel_options=options)
            files.append(path.name)
        write_table_xlsx(pd.DataFrame(failures,columns=['Symbol','Error']),stage/'failures.xlsx','Failures', excel_options=options)
        manifest = {**metadata,'files':files,'rows':rows,'common_valid_rows':common,
            'successful_symbols':len(records)-len(failures),'failed_symbols':len(failures),'audits':audits}
        (stage/'metadata.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,default=str,allow_nan=False),encoding='utf-8')
        stage.rename(target)
        return {**manifest,'directory':str(target)}
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise


# Formula research uses a stable per-symbol layout, not trading signals.
FORMULA_ANCHOR = 10001
FORMULA_HEADERS = ('Date', 'Symbol', 'Close', 'Open', 'High', 'Low', 'Volume', 'Observed')
_XLSX_HEADERS = {
    'date': '交易日期', 'symbol': '股票代碼', 'close': '收盤價',
    'open': '開盤價', 'high': '最高價', 'low': '最低價', 'volume': '成交量',
    'observed': '實際有行情', 'commonvalid': '共同有效樣本', 'error': '錯誤訊息',
    'timestamp': '時間', 'timestamp_utc': 'UTC 時間', 'equity': '資產淨值',
    'cash': '現金', 'position': '持倉', 'drawdown': '回撤',
    'price': '價格', 'quantity': '數量', 'qty': '數量', 'side': '方向',
    'fee': '手續費', 'commission': '佣金', 'tax': '交易稅',
    'status': '狀態', 'group': '分類', 'volatility': '波動率',
    'er': '效率比率', 'volatility_cutoff': '波動率分界值',
    'er_cutoff': '效率比率分界值', 'backend': '運算後端',
    'execution_mode': '執行模式', 'order_id': '訂單編號',
    'instrument_id': '商品識別碼', 'action': '買賣方向',
    'filled_at': '成交時間', 'as_of': '估值時間', 'reason': '原因',
    'batch_id': '批次識別碼', 'interval': '資料週期',
    'observations': '觀察筆數', 'rows': '資料列數', 'source': '資料來源',
    'start_date': '開始日期', 'end_date': '結束日期', 'audit': '資料品質紀錄',
}


# Localize presentation only. Unknown terms remain in their original language.
_XLSX_TEXT = {
    'Info': '資料資訊', 'Settings': '設定', 'Formulas': '公式',
    'Instructions': '使用說明', 'Failures': '失敗紀錄', 'Data': '資料',
    'Key': '設定項目', 'Value': '設定值', 'Name': '欄位名稱',
    'Formula': '公式', 'Template': '公式模板', 'MinOffset': '最小列偏移',
    'MaxOffset': '最大列偏移', 'Item': '項目', 'Content': '內容',
    'format_version': '格式版本', 'anchor_row': '基準列', 'symbols': '股票代碼',
    'start': '開始日期', 'end': '結束日期', 'basis': '價格基礎',
    'formula_anchor': '公式基準列', 'calculation': '計算方式', 'purpose': '研究用途',
    'price_basis': '價格基礎', 'missing_rule': '缺漏資料規則',
    'raw': '未還原價格', 'adjusted': '還原價格',
    'Calculated directly; no cell formulas': '直接計算完成；不含儲存格公式',
    'Formula environment v2': '公式研究環境 v2',
    'output_mode': '輸出模式', 'data_source': '資料來源', 'computing_snapshot': '運算設定（紀錄）',
    'new': '建立新 XLSX（保留公式）', 'values': '建立新 XLSX（純數值）',
    'convert': '轉換既有 XLSX（純數值）', 'update': '更新既有 XLSX（指定股票工作表）',
    'Calculated by Excel; cell formulas replaced with values': '已由 Excel 計算；儲存格公式已轉為數值',
    'Excel recalculates on open; cached results not available': 'Excel 開啟時重新計算；尚無快取計算結果',
    'Research only; forward returns must not enter trading signals': '僅供研究；遠期報酬不得用於交易訊號',
    'One row per expected session; missing sessions blank with Observed=0': '每個預期交易日一列；缺漏日留白且實際有行情為 0',
    'Formula environment v1': '公式研究環境 v1', 'Anchor row': '公式基準列',
    'Columns': '欄位位置', 'Editing': '編輯方式', 'Limits': '公式限制', 'Policy': '資料政策',
    'A Date / B Symbol / C Close / D Open / E High / F Low / G Volume / H Observed': 'A 交易日期 / B 股票代碼 / C 收盤價 / D 開盤價 / E 最高價 / F 最低價 / G 成交量 / H 實際有行情',
    'Use local A1 references at anchor 10001; relative, absolute and mixed references are supported.': '以第 10001 列為當日，支援本表 A1 相對、絕對及混合引用。',
    'Formula cells are stored as text. Excel calculates only generated result workbooks.': '環境檔的公式以文字儲存，只有研究結果活頁簿會由 Excel 計算。',
    'Local A1 references only; no other sheet, workbook names, external data, macros or dynamic references.': '支援本表 A1 引用及 LET/LAMBDA 區域名稱；禁止跨表、活頁簿名稱、外部資料、巨集或動態引用。',
    'Global/ENV market and task policies are resolved by Backtest_v4, not overridden by this file.': '行情及任務政策由 Backtest_v4 全域與 ENV 設定決定，不由本檔覆蓋。',
}


def _excel_options(overrides=None):
    defaults = DEFAULTS['indicator_research']
    return validate_research_excel_options({**defaults, **(overrides or {})})


def _localized(text, language, translation=None):
    if not isinstance(text, str):
        return text
    zh = translation if translation is not None else _XLSX_TEXT.get(text, text)
    if language == 'en' or zh == text:
        return text
    return zh if language == 'zh' else f'{zh} ({text})'


def _xlsx_header(name, language=None):
    if not isinstance(name, str):
        return name
    if language is None:
        language = _excel_options()[0]
    match = re.fullmatch(r'Forward_([0-9]+)D', name)
    zh = f'未來{match[1]}日報酬率' if match else _XLSX_HEADERS.get(name.casefold(), name)
    return _localized(name, language, zh)


def _number_format(digits):
    return '0' if digits == 0 else '0.' + '0' * digits


def _aliases(text):
    return {_localized(text, language) for language in ('en', 'zh', 'both')}


def _canonical(value, allowed):
    matches = [key for key in allowed if value in _aliases(key)]
    if len(matches) != 1:
        raise ValueError(f'Unknown or ambiguous environment field: {value!r}')
    return matches[0]


def _environment_sheet(wb, title):
    names = [name for name in wb.sheetnames if name in _aliases(title)]
    if len(names) != 1:
        raise ValueError(f'Missing or ambiguous {title} worksheet.')
    return wb[names[0]]


def _header_matches(row, names):
    return tuple(row) in {tuple(_localized(n, lang) for n in names) for lang in ('en','zh','both')}


def _formula_local_names(tokens):
    """Locate LET bindings and LAMBDA parameters without evaluating Excel syntax."""
    stack, bindings = [], []
    for index, token in enumerate(tokens):
        if token.subtype == 'OPEN' and token.type in ('FUNC', 'PAREN', 'ARRAY'):
            stack.append((token.value[:-1].upper().removeprefix('_XLFN.'), index + 1, []))
        elif token.type == 'SEP' and token.subtype == 'ARG' and stack:
            kind, begin, args = stack[-1]
            args.append((begin, index))
            stack[-1] = (kind, index + 1, args)
        elif token.subtype == 'CLOSE' and stack:
            kind, begin, args = stack.pop()
            args.append((begin, index))
            declarations = args[:-1:2] if kind == 'LET' else args[:-1] if kind == 'LAMBDA' else []
            for lo, hi in declarations:
                parts = [t for t in tokens[lo:hi] if t.type not in ('WHITE-SPACE', 'WSPACE')]
                if len(parts) == 1 and re.fullmatch(r'[^\W\d]\w*', parts[0].value, re.UNICODE):
                    # The declaration itself and subsequent uses stay inside this call.
                    bindings.append((parts[0].value.casefold(), lo, index))
    return bindings


def _formula_windows(formula):
    """Return direct local reference bounds, separating fixed and relative rows."""
    from openpyxl.formula import Tokenizer
    from openpyxl.utils import column_index_from_string
    tokens = Tokenizer(formula).items
    bindings = _formula_local_names(tokens)
    relative, absolute = [0], []
    whole_column = False
    for index, token in enumerate(tokens):
        if token.type == 'FUNC' and token.subtype == 'OPEN':
            function = token.value[:-1].upper().removeprefix('_XLFN.').removeprefix('_XLWS.')
            if (any(c in function for c in "![]|\\:/") or function in {
                'INDIRECT', 'OFFSET', 'WEBSERVICE', 'RTD', 'STOCKHISTORY',
                'IMAGE', 'HYPERLINK', 'CALL', 'REGISTER.ID', 'EXEC', 'RUN',
            } or function.startswith('CUBE')):
                raise ValueError(f'External data or dynamic references are not allowed: {token.value}')
        elif token.type == 'OPERAND' and token.subtype == 'RANGE':
            if any(local == token.value.casefold() and lo <= index < hi for local, lo, hi in bindings):
                continue
            parts = token.value.split(':')
            cells = [re.fullmatch(r'\$?([A-Za-z]{1,3})(\$?)([1-9][0-9]*)', x) for x in parts]
            cols = [re.fullmatch(r'\$?([A-Za-z]{1,3})', x) for x in parts]
            rows = [re.fullmatch(r'(\$?)([1-9][0-9]*)', x) for x in parts]
            if len(parts) in (1, 2) and all(cells):
                if any(column_index_from_string(m[1]) > EXCEL_COLUMNS for m in cells):
                    raise ValueError(f'Column outside Excel limits: {token.value}')
                refs = [(m[2], int(m[3])) for m in cells]
            elif len(parts) == 2 and all(cols):
                if any(column_index_from_string(m[1]) > EXCEL_COLUMNS for m in cols):
                    raise ValueError(f'Column outside Excel limits: {token.value}')
                whole_column = True
                refs = []
            elif len(parts) == 2 and all(rows):
                refs = [(m[1], int(m[2])) for m in rows]
            else:
                raise ValueError(f'Only local A1 references and LET/LAMBDA names are allowed: {token.value}')
            for fixed, row in refs:
                if row > EXCEL_ROWS + 1:
                    raise ValueError(f'Row outside Excel limits: {token.value}')
                if fixed:
                    absolute.append(row)
                else:
                    relative.append(row - FORMULA_ANCHOR)
    return min(relative), max(relative), min(absolute, default=None), max(absolute, default=None), whole_column


def validate_formula_specs(specs):
    """Enforce local data boundaries; Excel validates functions and calculation."""
    if len(specs) + len(FORMULA_HEADERS) + 1 > EXCEL_COLUMNS:
        raise ValueError('Too many formula columns.')
    used = {x.casefold() for x in (*FORMULA_HEADERS, 'CommonValid')}
    used.update(_xlsx_header(x, lang).casefold() for x in (*FORMULA_HEADERS, 'CommonValid') for lang in ('zh','en','both'))
    result = []
    for name, formula in specs:
        if not isinstance(name, str) or not isinstance(formula, str):
            raise ValueError('Formula name and expression must be text.')
        name, formula = name.strip(), formula.strip()
        if not name or len(name) > 128 or name.casefold() in used or any(c in name for c in '\r\n\t'):
            raise ValueError(f'Invalid or duplicate column: {name!r}')
        if not formula.startswith('=') or len(formula) > 8192 or any(c in formula for c in '\r\n\t'):
            raise ValueError(f'Invalid formula: {name}')
        lo, hi, _, _, _ = _formula_windows(formula)
        used.add(name.casefold())
        result.append((name, formula, lo, hi))
    return result


def default_formula_specs(periods, horizons):
    a = FORMULA_ANCHOR
    specs = []
    for n in periods:
        lo = a-n+1
        specs.append((f'RSV_{n}', f'=IF(MAX(E{lo}:E{a})=MIN(F{lo}:F{a}),"",100*(C{a}-MIN(F{lo}:F{a}))/(MAX(E{lo}:E{a})-MIN(F{lo}:F{a})))'))
    for n in horizons:
        specs.append((f'Forward_{n}D', f'=C{a+n}/C{a}-1'))
    validate_formula_specs(specs)
    return specs


def _excel_value(value):
    # Preserve timezone and Decimal semantics as text; never interpret data as formulas.
    from datetime import datetime, date
    from decimal import Decimal
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if value is None or pd.isna(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (str, int, float, bool, datetime, date)):
        if isinstance(value, float) and not np.isfinite(value):
            return str(value)
        return value
    return str(value)


def _literal(cell, value):
    value = _excel_value(value)
    if isinstance(value, str) and len(value) > 32767:
        raise ValueError('Excel cell text limit exceeded; no data silently truncated.')
    cell.value = value
    if isinstance(value, str):
        cell.data_type = 's'


def _append_literals(sheet, values):
    row = getattr(sheet, '_research_next_row', 1)
    sheet._research_next_row = row + 1
    for col, value in enumerate(values, 1):
        _literal(sheet.cell(row, col), value)


def _format_sheet(sheet):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    sheet.freeze_panes = 'C2'
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='25465C')
        sheet.column_dimensions[cell.column_letter].width = min(42, max(14, len(str(cell.value))+3))


def _save_workbook(wb, destination):
    import os
    path = Path(destination)
    if path.suffix.lower() != '.xlsx':
        raise ValueError('Expected .xlsx')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(suffix='.xlsx', dir=path.parent)
    os.close(fd)
    try:
        wb.save(temp)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
        wb.close()


def write_table_xlsx(frame, destination, title='Data', *, excel_options=None):
    """Export values only; split rows by worksheet and keep literal text safe."""
    from openpyxl import Workbook
    if len(frame.columns) > EXCEL_COLUMNS:
        raise ValueError('Excel column limit exceeded.')
    language, digits = excel_options if excel_options is not None else _excel_options()
    wb = Workbook()
    wb.remove(wb.active)
    for offset in range(0, max(1, len(frame)), EXCEL_ROWS):
        display_title = _localized(title, language) if excel_options is not None else title
        sheet = wb.create_sheet(f'{display_title}_{offset//EXCEL_ROWS+1}')
        _append_literals(sheet, [_xlsx_header(name, language) for name in frame.columns])
        for row in frame.iloc[offset:offset+EXCEL_ROWS].itertuples(index=False, name=None):
            _append_literals(sheet, row)
            if excel_options is not None:
                for j, name in enumerate(frame.columns, 1):
                    cell = sheet.cell(sheet._research_next_row-1, j)
                    if cell.data_type == 'n' and cell.value is not None and str(name).casefold() not in ('volume','observed','commonvalid','date','symbol'):
                        cell.number_format = _number_format(digits)
        _format_sheet(sheet)
    _save_workbook(wb, destination)


def save_formula_environment(destination, configuration, specs, *, excel_options=None):
    from openpyxl import Workbook
    validated = validate_formula_specs(specs)
    config = _validate_formula_configuration(configuration)
    language, _ = excel_options if excel_options is not None else _excel_options()
    t = lambda text: _localized(text, language)
    wb = Workbook()
    sheet = wb.active
    sheet.title = t('Settings')
    _append_literals(sheet, (t('Key'), t('Value')))
    version = '2' if 'output_mode' in config else '1'
    for key, value in [('format_version',version), ('anchor_row',FORMULA_ANCHOR), *config.items()]:
        _append_literals(sheet, (t(key), t(value) if key in ('basis','output_mode') else value))
    _format_sheet(sheet)
    sheet = wb.create_sheet(t('Formulas'))
    _append_literals(sheet, (t('Name'), t('Formula')))
    for name, formula, _, _ in validated:
        _append_literals(sheet, (name, formula))
    _format_sheet(sheet)
    sheet.column_dimensions['B'].width = 100
    sheet = wb.create_sheet(t('Instructions'))
    for row in [(f'Formula environment v{version}',), ('Anchor row', FORMULA_ANCHOR),
                ('Columns', 'A Date / B Symbol / C Close / D Open / E High / F Low / G Volume / H Observed'),
                ('Formula', 'Use local A1 references at anchor 10001; relative, absolute and mixed references are supported.'),
                ('Editing', 'Formula cells are stored as text. Excel calculates only generated result workbooks.'),
                ('Limits', 'Local A1 references only; no other sheet, workbook names, external data, macros or dynamic references.'),
                ('Policy', 'Global/ENV market and task policies are resolved by Backtest_v4, not overridden by this file.')]:
        _append_literals(sheet, tuple(t(value) for value in row))
    sheet.column_dimensions['A'].width = 28
    sheet.column_dimensions['B'].width = 105
    _save_workbook(wb, destination)


def _validate_formula_configuration(configuration):
    from datetime import date
    required = {'symbols','start','end','basis'}
    extra = {'output_mode','data_source','computing_snapshot'}
    if not required <= set(configuration) or not set(configuration) <= required | extra:
        raise ValueError('Invalid formula environment settings.')
    if set(configuration) & extra and 'output_mode' not in configuration:
        raise ValueError('Missing output mode.')
    symbols = parse_symbols(configuration['symbols'])
    start = date.fromisoformat(str(configuration['start']))
    end = date.fromisoformat(str(configuration['end']))
    if start > end or configuration['basis'] not in ('raw','adjusted'):
        raise ValueError('Invalid formula environment range or price basis.')
    result = {'symbols': ','.join(symbols), 'start':start.isoformat(), 'end':end.isoformat(), 'basis':configuration['basis']}
    if 'output_mode' in configuration:
        mode = configuration['output_mode']
        if mode not in ('new','values','convert','update'):
            raise ValueError('Invalid output mode.')
        result['output_mode'] = mode
        if configuration.get('data_source', 'yfinance / TWSE 日線') != 'yfinance / TWSE 日線':
            raise ValueError('此版本僅支援 yfinance / TWSE 日線')
        result['data_source'] = 'yfinance / TWSE 日線'
        if 'computing_snapshot' in configuration:
            snapshot = configuration['computing_snapshot']
            if not isinstance(snapshot, str) or not isinstance(json.loads(snapshot), dict):
                raise ValueError('Invalid computing snapshot.')
            result['computing_snapshot'] = snapshot
    return result


def load_formula_environment(filename):
    from openpyxl import load_workbook
    if Path(filename).suffix.lower() != '.xlsx':
        raise ValueError('Expected .xlsx formula environment.')
    wb = load_workbook(filename, read_only=True, data_only=False, keep_links=False)
    try:
        rows = iter(_environment_sheet(wb, 'Settings').values)
        if not _header_matches(next(rows, ()), ('Key','Value')):
            raise ValueError('Invalid Settings header.')
        config = {}
        for key, value in rows:
            if key is None and value is None:
                continue
            key = _canonical(key, ('format_version','anchor_row','symbols','start','end','basis','output_mode','data_source','computing_snapshot'))
            if key in config:
                raise ValueError('Duplicate setting.')
            if key == 'basis': value = _canonical(value, ('raw','adjusted'))
            if key == 'output_mode': value = _canonical(value, ('new','values','convert','update'))
            config[key] = value
        version = str(config.pop('format_version', ''))
        if version not in ('1','2') or config.pop('anchor_row', None) != FORMULA_ANCHOR or (version == '2') != ('output_mode' in config):
            raise ValueError('Unsupported formula environment version.')
        config = _validate_formula_configuration(config)
        rows = iter(_environment_sheet(wb, 'Formulas').values)
        if not _header_matches(next(rows, ()), ('Name','Formula')):
            raise ValueError('Invalid Formulas header.')
        specs = [(name, formula) for name, formula in rows if name is not None or formula is not None]
        return config, [(name, formula) for name, formula, _, _ in validate_formula_specs(specs)]
    finally:
        wb.close()


def _write_formula_sheet(sheet, record, specs, excel_options=None):
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import get_column_letter
    from datetime import date
    language, digits = excel_options if excel_options is not None else _excel_options()
    frame = record['frame'].copy()
    if frame.empty or frame['Date'].duplicated().any():
        raise ValueError('Invalid research observations.')
    frame = frame.set_index('Date')
    observed = set(frame.index.astype(str))
    frame.index = frame.index.astype(str)
    missing = set(record['audit']['missing_dates'])
    if missing & observed:
        raise ValueError('Observed/missing overlap.')
    dates = sorted(observed | missing)
    if len(dates) > EXCEL_ROWS:
        raise ValueError('One symbol exceeds Excel row limit; refusing to split a formula window.')
    _append_literals(sheet, (*(_xlsx_header(n, language) for n in FORMULA_HEADERS), *(name for name, _, _, _ in specs), _xlsx_header('CommonValid', language)))
    last = len(dates)+1
    # Parse each template once per sheet; translate the same tokens for each row.
    translations = [(j, get_column_letter(j), Translator(formula, origin=f'{get_column_letter(j)}{FORMULA_ANCHOR}'), _formula_windows(formula))
                    for j, (_, formula, lo, hi) in enumerate(specs, len(FORMULA_HEADERS)+1)]
    for r, day in enumerate(dates, 2):
        values = [frame.at[day, k] if day in observed else None for k in FORMULA_HEADERS[2:7]]
        _append_literals(sheet, (date.fromisoformat(day), record['symbol'], *values, int(day in observed)))
        sheet.cell(r,1).number_format = 'yyyy-mm-dd'
        for col in range(3, 7):
            sheet.cell(r,col).number_format = _number_format(digits)
        for col in (7, 8):
            sheet.cell(r,col).number_format = '0'
        for j, col, translator, (lo, hi, fixed_lo, fixed_hi, whole_column) in translations:
            first, end = r+lo, r+hi
            if first < 2 or end > last or (fixed_hi is not None and fixed_hi > last):
                continue
            if fixed_lo is not None:
                first = min(first, max(2, fixed_lo))
                end = max(end, fixed_hi)
            if whole_column:
                first, end = 2, last
            expr = translator.translate_formula(f'{col}{r}')[1:]
            n = end-first+1
            guarded = f'=IF(COUNTIF($H{first}:$H{end},1)={n},{expr},"")'
            if len(guarded) > 8192:
                raise ValueError('Generated formula exceeds Excel length limit.')
            sheet.cell(r,j, guarded).number_format = _number_format(digits)
        j = len(FORMULA_HEADERS)+len(specs)+1
        if specs:
            end = get_column_letter(j-1)
            sheet.cell(r,j, f'=AND(H{r}=1,COUNT(I{r}:{end}{r})={len(specs)})')
        else:
            sheet.cell(r,j, f'=H{r}=1')
    _format_sheet(sheet)
    return len(dates)


def save_formula_export(records, directory, metadata, formula_specs, *, values_only=False, phase=None):
    from openpyxl import Workbook
    from openpyxl.workbook.properties import CalcProperties
    specs = validate_formula_specs(formula_specs)
    options = _excel_options(metadata)
    language, digits = options
    t = lambda text: _localized(text, language)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / ('formula_research_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    stage = Path(tempfile.mkdtemp(prefix='.research-', dir=root))
    wb = Workbook()
    wb.calculation = CalcProperties(calcMode='auto', fullCalcOnLoad=True, forceFullCalc=True)
    info = wb.active
    info.title = t('Info')
    for row in [('Item','Content'), ('formula_anchor',FORMULA_ANCHOR), ('calculation','Calculated by Excel; cell formulas replaced with values' if values_only else 'Excel recalculates on open; cached results not available'), ('purpose','Research only; forward returns must not enter trading signals'), ('price_basis',metadata['price_basis']), ('missing_rule','One row per expected session; missing sessions blank with Observed=0')]:
        _append_literals(info, tuple(t(value) for value in row))
    _format_sheet(info)
    info.column_dimensions['A'].width = 32
    info.column_dimensions['B'].width = 95
    from openpyxl.styles import Alignment
    for row in info.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical='top')
        info.row_dimensions[row[0].row].height = 45
    failures, audits = [], []
    rows = worksheet_rows = 0
    try:
        for i, record in enumerate(records, 1):
            audit = {'symbol':record['symbol'], 'audit':record['audit'], 'error':record['error']}
            if record['frame'] is None:
                failures.append((record['symbol'],record['error']))
            else:
                sheet = wb.create_sheet(f'{i:04d}_{record["symbol"]}')
                if phase: phase(f'寫入公式 XLSX {i}/{len(records)}：{record["symbol"]}')
                worksheet_rows += _write_formula_sheet(sheet, record, specs, options)
                rows += len(record['frame'])
                audit.update(rows=len(record['frame']), sheet=sheet.title)
            audits.append(audit)
        sheet = wb.create_sheet(t('Formulas'))
        _append_literals(sheet, tuple(t(n) for n in ('Name','Template','MinOffset','MaxOffset')))
        for item in specs:
            _append_literals(sheet, item)
        _format_sheet(sheet)
        sheet.column_dimensions['B'].width = 100
        sheet = wb.create_sheet(t('Failures'))
        _append_literals(sheet, tuple(_xlsx_header(n, language) for n in ('Symbol','Error')))
        for item in failures:
            _append_literals(sheet, item)
        _format_sheet(sheet)
        _save_workbook(wb, stage/'research_data.xlsx')
        common_valid_rows = None
        if values_only:
            from backend.research.xlsx_values import convert_xlsx_values
            from openpyxl.utils import get_column_letter
            from time import perf_counter
            started = perf_counter()
            common_column = get_column_letter(len(FORMULA_HEADERS)+len(specs)+1)
            columns = {a['sheet']:common_column for a in audits if 'sheet' in a}
            counts = {}
            converted = convert_xlsx_values(stage/'research_data.xlsx', stage/'values.xlsx', phase=phase,
                                            common_columns=columns, common_counts=counts)
            converted.replace(stage/'research_data.xlsx')
            if set(counts) != set(columns):
                raise RuntimeError('純數值結果工作表不完整')
            for audit in audits:
                if 'sheet' in audit: audit['common_valid'] = counts[audit['sheet']]
            common_valid_rows = sum(counts.values())
            metadata = {**metadata, 'implementation':'excel_full_rebuild_value2',
                        'conversion_elapsed_seconds':perf_counter()-started}
        manifest = {**metadata, 'files':['research_data.xlsx'], 'rows':rows, 'worksheet_rows':worksheet_rows,
            'common_valid_rows':common_valid_rows, 'excel_language':language, 'excel_decimal_places':digits, 'formula_calculation':'values_only' if values_only else 'pending_excel', 'formula_specs':[(x[0],x[1]) for x in specs],
            'successful_symbols':len(records)-len(failures), 'failed_symbols':len(failures), 'audits':audits}
        (stage/'metadata.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,default=str,allow_nan=False),encoding='utf-8')
        stage.rename(target)
        return {**manifest,'directory':str(target)}
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    finally:
        wb.close()
