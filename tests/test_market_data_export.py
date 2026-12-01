"""Offline regression for raw market export, no Excel process or network."""
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch
import sys

import pandas as pd
from openpyxl import load_workbook
from backend.settings.app_settings import DEFAULTS
from backend.research.market_data_export import run_market_data_export, DEFAULT_FIELDS


def test_export():
    provider = ModuleType('backend.market.yfinance_backtest')
    class DataError(Exception): pass
    provider.YFinanceDataError = DataError
    calls = []
    def download(symbol, start, end, **kwargs):
        calls.append((symbol, kwargs))
        if symbol == '9999.TW': raise DataError('=unsafe-text')
        frame = pd.DataFrame({'trading_date':['2025-01-02','2025-01-06'],
                              'open':[10.125, 12.5], 'high':[11, 13], 'low':[9, 11],
                              'close':[10.23456789, 12], 'volume':[100, 0]})
        if symbol == '2330.TW':
            frame['buy_volume'] = [30, 0]; frame['sell_volume'] = [70, 0]
            frame['trade_value'] = [1020, 0]
        if kwargs['include_adjusted_close']: frame['adj_close'] = [9.0, 11.0]
        return frame, {'missing_dates':['2025-01-03'], 'missing_count':1}
    provider.download_twse_snapshot = download
    settings = deepcopy(DEFAULTS)
    settings['market']['missing_data_policy'] = 'skip_annotated'
    settings['indicator_research']['excel_language'] = 'en'
    settings['indicator_research']['excel_decimal_places'] = 2
    # An unusable compute backend cannot stop raw data export.
    settings['computing']['backend'] = 'not-installed'
    with TemporaryDirectory() as directory, patch.dict(sys.modules, {provider.__name__:provider}):
        args = (['2330.TW','2317.TW','9999.TW'],date(2025,1,2),date(2025,1,6),settings,directory)
        result = run_market_data_export(*args, fields=(*DEFAULT_FIELDS,'AdjClose'), policy_source='test')
        assert result['successful_symbols']==2 and result['failed_symbols']==1
        assert result['rows']==4 and result['worksheet_rows']==6
        assert calls[0][1]['include_adjusted_close'] and calls[0][1]['missing_data_policy']=='skip_annotated'
        assert calls[0][1]['policy_source']=='test'
        assert result['audits'][1]['field_availability']['BuyVolume']['available'] is False
        assert result['audits'][0]['field_availability']['BuyVolume']['available'] is True
        path = Path(result['directory'])/'market_data.xlsx'
        book = load_workbook(path, data_only=False, read_only=True)
        assert book.sheetnames == ['0001_2330.TW','0002_2317.TW','Failures']
        sheet = book[book.sheetnames[0]]
        header = [x.value for x in next(sheet.iter_rows())]
        rows = list(sheet.iter_rows(max_col=len(header)))
        def cell(row, col): return rows[row][header.index(col)]
        assert cell(1,'Date').value.date() == date(2025,1,2)
        assert abs(cell(1,'Close').value - 10.23456789)<1e-10 and cell(1,'Close').number_format=='0.00'
        assert cell(1,'AdjClose').value == 9.0 and cell(1,'BuyVolume').value == 30
        assert cell(1,'SellVolume').value == 70 and cell(2,'Observed').value==0
        assert cell(2,'Close').value is None and cell(2,'BuyVolume').value is None
        assert cell(3,'BuyVolume').value==0
        for sheet in book:
            assert all(c.data_type!='f' for row in sheet.iter_rows() for c in row)
        assert list(book['Failures'].iter_rows())[1][1].value=='=unsafe-text'
        b = list(book[book.sheetnames[1]].iter_rows(max_col=len(header), values_only=True))
        assert b[1][header.index('BuyVolume')] is None
        book.close()
        settings['indicator_research']['excel_language']='both'
        result = run_market_data_export(*args, fields=('Volume','BuyVolume'),layout='per_symbol')
        book=load_workbook(Path(result['directory'])/'market_data_0001_2330.TW.xlsx',read_only=True)
        assert list(book.active.values)[0]==('交易日期 (Date)','股票代碼 (Symbol)','成交量 (Volume)','買進量（來源原值） (BuyVolume)')
        book.close()
        assert len(result['files'])==3
        settings['task_queue']['error_policy']='strict'
        before=set(Path(directory).iterdir())
        try: run_market_data_export(['9999.TW'],*args[1:])
        except DataError: pass
        else: raise AssertionError('strict policy did not propagate error')
        assert set(Path(directory).iterdir())==before
    print('Raw export PASS: source values, missing dates and fields, zero vs blank, no formulas, both layouts, global policies')


if __name__=='__main__': test_export()
