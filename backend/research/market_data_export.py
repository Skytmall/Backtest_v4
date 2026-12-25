"""Export provider-reported daily market data, without formulas or Excel automation."""
from __future__ import annotations

import json
import math
import shutil
import tempfile
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from decimal import Decimal

import pandas as pd

from backend.settings.app_settings import validate_market_data_policy, validate_research_excel_options

# Stable legacy A:H ordering when all core columns are selected. Extra fields
# are only copied from an explicit provider field, never estimated.
FIELDS = (
    ('Close', '收盤價', ('close',)),
    ('Open', '開盤價', ('open',)),
    ('High', '最高價', ('high',)),
    ('Low', '最低價', ('low',)),
    ('Volume', '成交量', ('volume',)),
    ('Observed', '實際有行情', ()),
    ('AdjClose', '來源還原收盤價', ('adj_close', 'adj close')),
    ('TradeValue', '成交金額', ('trade_value', 'trading_value', 'trade_amount')),
    ('BuyVolume', '買進量（來源原值）', ('buy_volume', 'buy_quantity')),
    ('SellVolume', '賣出量（來源原值）', ('sell_volume', 'sell_quantity')),
    ('TradeCount', '成交筆數', ('trade_count', 'number_of_trades')),
)
FIELD_NAMES = tuple(x[0] for x in FIELDS)
DEFAULT_FIELDS = tuple(x for x in FIELD_NAMES if x != 'AdjClose')
LABELS = {'Date': '交易日期', 'Symbol': '股票代碼', 'Error': '錯誤訊息', **{k: v for k, v, _ in FIELDS}}
INTEGER_FIELDS = {'Volume', 'Observed', 'BuyVolume', 'SellVolume', 'TradeCount'}
MAX_DATA_ROWS = 1048575


def header(name, language):
    zh = LABELS.get(name, name)
    return zh if language == 'zh' else f'{zh} ({name})' if language == 'both' else name


def selected_fields(fields):
    requested = tuple(fields)
    if not requested or len(set(requested)) != len(requested) or not set(requested) <= set(FIELD_NAMES):
        raise ValueError('市場資料欄位選取無效')
    return tuple(k for k in FIELD_NAMES if k in requested)


def market_rows(snapshot, audit, symbol, fields):
    """Return dated source rows plus explicitly annotated missing sessions."""
    fields = selected_fields(fields)
    frame = snapshot.copy(deep=False)
    dates = pd.Index(pd.to_datetime(frame['trading_date'], errors='raise').dt.strftime('%Y-%m-%d'))
    if frame.empty or dates.hasnans or dates.has_duplicates or not dates.is_monotonic_increasing:
        raise ValueError('行情日期為空、重複或未排序')
    frame.index = dates
    observed = set(dates)
    missing = set(str(x) for x in audit.get('missing_dates', ())) - observed
    all_dates = sorted(observed | missing)
    source = {str(c).casefold(): c for c in frame.columns}
    mapped = {}
    for name, _, aliases in FIELDS:
        if name in fields and name != 'Observed':
            mapped[name] = next((source[a] for a in aliases if a in source), None)
            if name in ('Close', 'Open', 'High', 'Low', 'Volume') and mapped[name] is None:
                raise ValueError(f'行情缺少必要欄位：{name}')
    availability = {name: {'source_column': str(col) if col is not None else None,
                           'available': col is not None and bool(frame[col].notna().any())}
                    for name, col in mapped.items()}
    aligned = frame.reindex(all_dates)
    def rows():
        for i, day in enumerate(all_dates):
            row = [date.fromisoformat(day), symbol]
            for name in fields:
                if name == 'Observed':
                    row.append(int(day in observed))
                elif mapped[name] is None or day not in observed:
                    row.append(None)
                else:
                    value = aligned[mapped[name]].iat[i]
                    if pd.isna(value):
                        row.append(None)
                    else:
                        if hasattr(value, 'item'):
                            value = value.item()
                        if isinstance(value, Decimal):
                            value = float(value) if value != value.to_integral_value() else int(value)
                        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                            raise ValueError(f'{name} 含非有效數值：{day}')
                        row.append(value)
            yield row
    return rows(), len(all_dates), availability


def _write_sheet(book, name, rows, columns, language, digits):
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    sheet = book.create_sheet(name)
    sheet.freeze_panes = 'C2'
    for j, column in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(j)].width = max(15, min(42, len(header(column, language)) + 5))
    headers = []
    for column in columns:
        cell = WriteOnlyCell(sheet, value=header(column, language)); cell.font = Font(bold=True)
        headers.append(cell)
    sheet.append(headers)
    fmt = '0' if digits == 0 else '0.' + '0' * digits
    for row in rows:
        cells = []
        for column, value in zip(columns, row):
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = 's'  # no strings interpreted as formulas
            elif column == 'Date' and value is not None:
                cell.number_format = 'yyyy-mm-dd'
            elif isinstance(value, (int, float)):
                cell.number_format = '0' if column in INTEGER_FIELDS and float(value).is_integer() else fmt
            cells.append(cell)
        sheet.append(cells)


def run_market_data_export(symbols, start, end, settings, directory, fields=DEFAULT_FIELDS,
                           layout='combined', progress=None, phase=None, *, confirm_missing=None,
                           policy_source='explicit'):
    """Download through the existing audited provider and write values directly."""
    from backend.market.yfinance_backtest import download_twse_snapshot, YFinanceDataError
    from backend.market.provider_cache import cache_options
    options = cache_options(settings)
    from openpyxl import Workbook
    from itertools import islice
    fields = selected_fields(fields)
    symbols = tuple(symbols)
    if not symbols or start > end or layout not in ('combined', 'per_symbol'):
        raise ValueError('股票、日期或輸出配置無效')
    if settings['market']['default_interval'] != '1d':
        raise ValueError('市場資料匯出目前只支援日線')
    missing_policy = validate_market_data_policy(settings['market']['missing_data_policy'])
    error_policy = settings['task_queue']['error_policy']
    language, digits = validate_research_excel_options(settings['indicator_research'])
    root = Path(directory); root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.market-data-', dir=root))
    target = root / ('market_data_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8])
    columns = ('Date', 'Symbol', *fields)
    files, audits, failures = [], [], []
    total_rows = worksheet_rows = 0
    book = Workbook(write_only=True) if layout == 'combined' else None
    try:
        for i, symbol in enumerate(symbols, 1):
            if phase: phase(f'下載及驗證行情 {i}/{len(symbols)}：{symbol}')
            audit = {'missing_data_policy': missing_policy, 'policy_source': policy_source}
            try:
                snapshot, audit = download_twse_snapshot(symbol, start, end, missing_data_policy=missing_policy,
                    include_adjusted_close=('AdjClose' in fields), confirm_missing=confirm_missing, policy_source=policy_source, **options)
                rows, count, availability = market_rows(snapshot, audit, symbol, fields)
                # Validate one symbol before adding any sheet, so a failed symbol
                # cannot leave a partial sheet in a shared workbook.
                rows = list(rows)
            except (YFinanceDataError, ValueError, KeyError, ArithmeticError) as exc:
                if error_policy == 'strict': raise
                failures.append((symbol, str(exc)))
                audits.append({'symbol': symbol, 'audit': audit, 'error': str(exc)})
            else:
                if phase: phase(f'直接寫入市場數據 {i}/{len(symbols)}：{symbol}')
                dest = book if book is not None else Workbook(write_only=True)
                sheet_names = []
                iterator = iter(rows)
                for part, offset in enumerate(range(0, count, MAX_DATA_ROWS), 1):
                    sheet = f'{i:04d}_{symbol}' + (f'_{part}' if part > 1 else '')
                    _write_sheet(dest, sheet, islice(iterator, MAX_DATA_ROWS), columns, language, digits)
                    sheet_names.append(sheet)
                if book is None:
                    filename = f'market_data_{i:04d}_{symbol}.xlsx'
                    dest.save(stage / filename); dest.close(); files.append(filename)
                total_rows += len(snapshot); worksheet_rows += count
                audits.append({'symbol': symbol, 'audit': audit, 'error': '', 'rows': len(snapshot),
                               'worksheet_rows': count, 'sheets': sheet_names, 'field_availability': availability})
            if progress: progress(i, len(symbols)+1)
        if phase: phase('儲存純數值 XLSX 及資料品質紀錄……')
        if book is not None:
            _write_sheet(book, 'Failures', failures, ('Symbol', 'Error'), language, digits)
            book.save(stage / 'market_data.xlsx'); files.append('market_data.xlsx')
        else:
            failure_book = Workbook(write_only=True)
            _write_sheet(failure_book, 'Failures', failures, ('Symbol', 'Error'), language, digits)
            failure_book.save(stage / 'failures.xlsx'); failure_book.close(); files.append('failures.xlsx')
        manifest = {'source': 'yfinance', 'price_basis': 'provider_unadjusted_ohlcv',
                    'requested_start': start.isoformat(), 'requested_end': end.isoformat(),
                    'missing_data_policy': missing_policy, 'policy_source': policy_source, 'error_policy': error_policy,
                    'implementation': 'raw_market_values_only', 'layout': layout, 'fields': list(columns),
                    'excel_language': language, 'excel_decimal_places': digits,
                    'files': files, 'rows': total_rows, 'worksheet_rows': worksheet_rows,
                    'successful_symbols': len(symbols)-len(failures), 'failed_symbols': len(failures), 'audits': audits,
                    'missing_field_rule': 'unavailable provider fields are blank; no estimates',
                    'missing_session_rule': 'missing expected sessions blank; Observed=0 if selected'}
        (stage / 'metadata.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2, default=str, allow_nan=False), encoding='utf-8')
        stage.rename(target)
        if progress: progress(len(symbols)+1, len(symbols)+1)
        return {**manifest, 'directory': str(target)}
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    finally:
        if book is not None: book.close()
