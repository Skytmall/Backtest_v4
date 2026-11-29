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


def run_indicator_research(symbols, start, end, periods, horizons, basis, include_ohlcv, settings, directory, progress=None, phase=None, *, confirm_missing=None, policy_source="explicit", formula_specs=None):
    from backend.computing.computing_engine import ComputingEngine
    from backend.computing.computing_profile import create_computing_profile
    from backend.computing.backend_registry import BackendRegistry
    from backend.market.yfinance_backtest import download_twse_snapshot, YFinanceDataError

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
                    confirm_missing=confirm_missing, policy_source=policy_source)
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
    if formula_specs is None:
        result = save_export(ordered, directory, metadata)
    else:
        metadata['implementation'] = 'excel_formulas_pending_recalculation'
        result = save_formula_export(ordered, directory, metadata, formula_specs)
    if progress:
        progress(2*total,2*total)
    return result


def save_export(records, directory, metadata):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / ('indicator_research_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    stage = Path(tempfile.mkdtemp(prefix='.research-', dir=root))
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
            write_table_xlsx(frame, path)
            files.append(path.name)
        write_table_xlsx(pd.DataFrame(failures,columns=['Symbol','Error']),stage/'failures.xlsx','Failures')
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


def _xlsx_header(name):
    if not isinstance(name, str):
        return name
    match = re.fullmatch(r'Forward_([0-9]+)D', name)
    if match:
        return f'未來{match[1]}日報酬率'
    return _XLSX_HEADERS.get(name.casefold(), name)
_ALLOWED_FUNCTIONS = frozenset('ABS AVERAGE AVERAGEIF AVERAGEIFS COUNT COUNTA COUNTIF COUNTIFS IF IFERROR AND OR NOT ISNUMBER MAX MIN MEDIAN SUM SUMIF SUMIFS PRODUCT ROUND ROUNDUP ROUNDDOWN INT MOD SQRT POWER LOG LN EXP STDEV STDEV.S STDEV.P VAR.S VAR.P PERCENTILE.INC PERCENTILE.EXC RANK.EQ CORREL SIGN'.split())


def validate_formula_specs(specs):
    """Only local raw-data cell references and explicitly supported functions."""
    from openpyxl.formula import Tokenizer
    if len(specs) + len(FORMULA_HEADERS) + 1 > EXCEL_COLUMNS:
        raise ValueError('Too many formula columns.')
    used = {x.casefold() for x in (*FORMULA_HEADERS, 'CommonValid')}
    used.update(_xlsx_header(x).casefold() for x in (*FORMULA_HEADERS, 'CommonValid'))
    result = []
    for name, formula in specs:
        if not isinstance(name, str) or not isinstance(formula, str):
            raise ValueError('Formula name and expression must be text.')
        name, formula = name.strip(), formula.strip()
        if not name or len(name) > 128 or name.casefold() in used or any(c in name for c in '\r\n\t'):
            raise ValueError(f'Invalid or duplicate column: {name!r}')
        if not formula.startswith('=') or len(formula) > 7500 or any(c in formula for c in '\r\n\t'):
            raise ValueError(f'Invalid formula: {name}')
        offsets = [0]
        for token in Tokenizer(formula).items:
            if token.type == 'FUNC' and token.subtype == 'OPEN':
                if token.value[:-1].upper() not in _ALLOWED_FUNCTIONS:
                    raise ValueError(f'Unsupported function in {name}: {token.value}')
            elif token.type == 'OPERAND' and token.subtype == 'RANGE':
                match = re.fullmatch(r'\$?([C-Gc-g])([1-9][0-9]*)(?::\$?([C-Gc-g])([1-9][0-9]*))?', token.value)
                if not match:
                    raise ValueError(f'Only relative-row local C:G references are allowed: {token.value}')
                for row in (match[2], match[4]):
                    if row:
                        offset = int(row) - FORMULA_ANCHOR
                        if abs(offset) > 10000:
                            raise ValueError('Formula window exceeds 10000 sessions.')
                        offsets.append(offset)
            elif token.type == 'OPERAND' and token.subtype not in ('NUMBER', 'TEXT', 'LOGICAL'):
                raise ValueError(f'Unsupported operand: {token.value}')
            elif token.type not in ('FUNC', 'OPERAND', 'OPERATOR-PREFIX', 'OPERATOR-INFIX', 'OPERATOR-POSTFIX', 'PAREN', 'SEP', 'WHITE-SPACE', 'WSPACE'):
                raise ValueError(f'Unsupported formula syntax: {token.value}')
        used.add(name.casefold())
        result.append((name, formula, min(offsets), max(offsets)))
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


def write_table_xlsx(frame, destination, title='Data'):
    """Export values only; split rows by worksheet and keep literal text safe."""
    from openpyxl import Workbook
    if len(frame.columns) > EXCEL_COLUMNS:
        raise ValueError('Excel column limit exceeded.')
    wb = Workbook()
    wb.remove(wb.active)
    for offset in range(0, max(1, len(frame)), EXCEL_ROWS):
        sheet = wb.create_sheet(f'{title}_{offset//EXCEL_ROWS+1}')
        _append_literals(sheet, [_xlsx_header(name) for name in frame.columns])
        for row in frame.iloc[offset:offset+EXCEL_ROWS].itertuples(index=False, name=None):
            _append_literals(sheet, row)
        _format_sheet(sheet)
    _save_workbook(wb, destination)


def save_formula_environment(destination, configuration, specs):
    from openpyxl import Workbook
    validated = validate_formula_specs(specs)
    config = _validate_formula_configuration(configuration)
    wb = Workbook()
    sheet = wb.active
    sheet.title = 'Settings'
    for row in [('設定項目','設定值'), ('format_version','1'), ('anchor_row',FORMULA_ANCHOR), *config.items()]:
        _append_literals(sheet, row)
    _format_sheet(sheet)
    sheet = wb.create_sheet('Formulas')
    _append_literals(sheet, ('欄位名稱','公式'))
    for name, formula, _, _ in validated:
        _append_literals(sheet, (name, formula))
    _format_sheet(sheet)
    sheet.column_dimensions['B'].width = 100
    sheet = wb.create_sheet('Instructions')
    for row in [('Formula environment v1',), ('Anchor row', FORMULA_ANCHOR),
                ('Columns', 'A Date / B Symbol / C Close / D Open / E High / F Low / G Volume / H Observed'),
                ('Formula', 'Use relative row references to C:G at anchor 10001. e.g. =AVERAGE(C9997:C10001)'),
                ('Editing', 'Formula cells are stored as text. Excel calculates only generated result workbooks.'),
                ('Limits', 'Local C:G only; no other sheet, named ranges, external links, absolute row, macros or arbitrary functions.'),
                ('Policy', 'Global/ENV market and task policies are resolved by Backtest_v4, not overridden by this file.')]:
        _append_literals(sheet, row)
    sheet.column_dimensions['A'].width = 28
    sheet.column_dimensions['B'].width = 105
    _save_workbook(wb, destination)


def _validate_formula_configuration(configuration):
    from datetime import date
    if set(configuration) != {'symbols','start','end','basis'}:
        raise ValueError('Invalid formula environment settings.')
    symbols = parse_symbols(configuration['symbols'])
    start = date.fromisoformat(str(configuration['start']))
    end = date.fromisoformat(str(configuration['end']))
    if start > end or configuration['basis'] not in ('raw','adjusted'):
        raise ValueError('Invalid formula environment range or price basis.')
    return {'symbols': ','.join(symbols), 'start':start.isoformat(), 'end':end.isoformat(), 'basis':configuration['basis']}


def load_formula_environment(filename):
    from openpyxl import load_workbook
    if Path(filename).suffix.lower() != '.xlsx':
        raise ValueError('Expected .xlsx formula environment.')
    wb = load_workbook(filename, read_only=True, data_only=False, keep_links=False)
    try:
        if not {'Settings','Formulas'}.issubset(wb.sheetnames):
            raise ValueError('Missing Settings or Formulas worksheet.')
        rows = iter(wb['Settings'].values)
        if tuple(next(rows, ())) not in (('Key','Value'), ('設定項目','設定值')):
            raise ValueError('Invalid Settings header.')
        config = {}
        for key, value in rows:
            if key is None and value is None:
                continue
            if key in config:
                raise ValueError('Duplicate setting.')
            config[key] = value
        if str(config.pop('format_version', '')) != '1' or config.pop('anchor_row', None) != FORMULA_ANCHOR:
            raise ValueError('Unsupported formula environment version.')
        config = _validate_formula_configuration(config)
        rows = iter(wb['Formulas'].values)
        if tuple(next(rows, ())) not in (('Name','Formula'), ('欄位名稱','公式')):
            raise ValueError('Invalid Formulas header.')
        specs = [(name, formula) for name, formula in rows if name is not None or formula is not None]
        return config, [(name, formula) for name, formula, _, _ in validate_formula_specs(specs)]
    finally:
        wb.close()


def _write_formula_sheet(sheet, record, specs):
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import get_column_letter
    from datetime import date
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
    _append_literals(sheet, (*map(_xlsx_header, FORMULA_HEADERS), *(name for name, _, _, _ in specs), _xlsx_header('CommonValid')))
    last = len(dates)+1
    for r, day in enumerate(dates, 2):
        values = [frame.at[day, k] if day in observed else None for k in FORMULA_HEADERS[2:7]]
        _append_literals(sheet, (date.fromisoformat(day), record['symbol'], *values, int(day in observed)))
        sheet.cell(r,1).number_format = 'yyyy-mm-dd'
        for j, (_, formula, lo, hi) in enumerate(specs, len(FORMULA_HEADERS)+1):
            if r+lo < 2 or r+hi > last:
                continue
            col = get_column_letter(j)
            expr = Translator(formula, origin=f'{col}{FORMULA_ANCHOR}').translate_formula(f'{col}{r}')[1:]
            n = hi-lo+1
            sheet.cell(r,j, f'=IF(COUNTIF($H{r+lo}:$H{r+hi},1)={n},{expr},"")')
        j = len(FORMULA_HEADERS)+len(specs)+1
        if specs:
            end = get_column_letter(j-1)
            sheet.cell(r,j, f'=AND(H{r}=1,COUNT(I{r}:{end}{r})={len(specs)})')
        else:
            sheet.cell(r,j, f'=H{r}=1')
    _format_sheet(sheet)
    return len(dates)


def save_formula_export(records, directory, metadata, formula_specs):
    from openpyxl import Workbook
    from openpyxl.workbook.properties import CalcProperties
    specs = validate_formula_specs(formula_specs)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / ('formula_research_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    stage = Path(tempfile.mkdtemp(prefix='.research-', dir=root))
    wb = Workbook()
    wb.calculation = CalcProperties(calcMode='auto', fullCalcOnLoad=True, forceFullCalc=True)
    info = wb.active
    info.title = 'Info'
    for row in [('項目','內容'), ('formula_anchor',FORMULA_ANCHOR), ('calculation','Excel recalculates on open; cached results not available'), ('purpose','Research only; forward returns must not enter trading signals'), ('price_basis',metadata['price_basis']), ('missing_rule','One row per expected session; missing sessions blank with Observed=0')]:
        _append_literals(info, row)
    _format_sheet(info)
    failures, audits = [], []
    rows = worksheet_rows = 0
    try:
        for i, record in enumerate(records, 1):
            audit = {'symbol':record['symbol'], 'audit':record['audit'], 'error':record['error']}
            if record['frame'] is None:
                failures.append((record['symbol'],record['error']))
            else:
                sheet = wb.create_sheet(f'{i:04d}_{record["symbol"]}')
                worksheet_rows += _write_formula_sheet(sheet, record, specs)
                rows += len(record['frame'])
                audit.update(rows=len(record['frame']), sheet=sheet.title)
            audits.append(audit)
        sheet = wb.create_sheet('Formulas')
        _append_literals(sheet, ('欄位名稱','公式模板','最小列偏移','最大列偏移'))
        for item in specs:
            _append_literals(sheet, item)
        _format_sheet(sheet)
        sheet.column_dimensions['B'].width = 100
        sheet = wb.create_sheet('Failures')
        _append_literals(sheet, ('股票代碼','錯誤訊息'))
        for item in failures:
            _append_literals(sheet, item)
        _format_sheet(sheet)
        _save_workbook(wb, stage/'research_data.xlsx')
        manifest = {**metadata, 'files':['research_data.xlsx'], 'rows':rows, 'worksheet_rows':worksheet_rows,
            'common_valid_rows':None, 'formula_calculation':'pending_excel', 'formula_specs':[(x[0],x[1]) for x in specs],
            'successful_symbols':len(records)-len(failures), 'failed_symbols':len(failures), 'audits':audits}
        (stage/'metadata.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,default=str,allow_nan=False),encoding='utf-8')
        stage.rename(target)
        return {**manifest,'directory':str(target)}
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    finally:
        wb.close()
