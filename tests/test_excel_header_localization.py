import ast
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from backend.research.indicator_research import (
    FORMULA_HEADERS, save_formula_environment, load_formula_environment,
    save_formula_export, validate_formula_specs, write_table_xlsx,
)


class ExcelHeaderTests(unittest.TestCase):
    def test_blank_gui_default(self):
        path = Path(__file__).resolve().parents[1] / 'frontend/pages/indicator_research_page.py'
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        page = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'IndicatorResearchPage')
        init = next(n for n in page.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
        calls = [n for n in ast.walk(init) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == '_set_formulas']
        self.assertEqual(len(calls), 1)
        self.assertEqual(ast.literal_eval(calls[0].args[0]), [])

    def test_environment_empty_and_legacy(self):
        config = dict(symbols='2330.TW', start='2020-01-02', end='2020-01-06', basis='raw')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'env.xlsx'
            for specs in ([], [('我的均線', '=AVERAGE(C10000:C10001)')]):
                save_formula_environment(path, config, specs)
                self.assertEqual(load_formula_environment(path), (config, specs))
                wb = load_workbook(path)
                self.assertEqual(wb['設定']['A1'].value, '設定項目')
                self.assertEqual(wb['公式']['A1'].value, '欄位名稱')
                wb['設定']['A1'], wb['設定']['B1'] = 'Key', 'Value'
                wb['公式']['A1'], wb['公式']['B1'] = 'Name', 'Formula'
                wb['設定'].title = 'Settings'
                wb['公式'].title = 'Formulas'
                for row, key in enumerate(('format_version','anchor_row','symbols','start','end','basis'), 2):
                    wb['Settings'].cell(row,1,key)
                wb['Settings']['B7'] = 'raw'
                wb.save(path)
                wb.close()
                self.assertEqual(load_formula_environment(path), (config, specs))

    def test_research_headers_and_windows(self):
        frame = pd.DataFrame([['2020-01-02','2330.TW',10,9,11,8,100],
                              ['2020-01-06','2330.TW',12,11,13,10,200]],
                             columns=FORMULA_HEADERS[:7])
        records = [dict(symbol='2330.TW', frame=frame, audit={'missing_dates':['2020-01-03']}, error='')]
        fixed = ['交易日期','股票代碼','收盤價','開盤價','最高價','最低價','成交量','實際有行情']
        with tempfile.TemporaryDirectory() as tmp:
            for specs in ([], [('Forward_5D','=C10001'), ('我的均線','=AVERAGE(C10000:C10001)')]):
                result = save_formula_export(records, tmp, {'price_basis':'raw'}, specs)
                wb = load_workbook(Path(result['directory'])/'research_data.xlsx')
                try:
                    sheet = wb['0001_2330.TW']
                    self.assertEqual([c.value for c in sheet[1]], fixed+[n for n,f in specs]+['共同有效樣本'])
                    self.assertEqual(sheet['H3'].value, 0)
                    self.assertIsNone(sheet['C3'].value)
                    if specs:
                        self.assertEqual(sheet['J4'].value, '=IF(COUNTIF($H3:$H4,1)=2,AVERAGE(C3:C4),"")')
                    else:
                        self.assertEqual(sheet['I3'].value, '=H3=1')
                finally:
                    wb.close()
        with self.assertRaises(ValueError):
            validate_formula_specs([('收盤價','=C10001')])

    def test_value_export(self):
        frame = pd.DataFrame({'Date':['2020-01-02'], 'Forward_5D':[.1], 'RSV_5':[50], 'custom':['=1+1']})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'values.xlsx'
            write_table_xlsx(frame,path)
            wb = load_workbook(path)
            try:
                self.assertEqual([c.value for c in wb.active[1]], ['交易日期','未來5日報酬率','RSV_5','custom'])
                self.assertEqual(wb.active['D2'].data_type,'s')
                self.assertEqual(list(frame.columns), ['Date','Forward_5D','RSV_5','custom'])
            finally:
                wb.close()


    def test_excel_options_and_persistence(self):
        from backend.settings.app_settings import AppSettings, validate_research_excel_options
        import json
        with tempfile.TemporaryDirectory() as tmp:
            manager = AppSettings(tmp)
            self.assertEqual(validate_research_excel_options(manager.load_global()['indicator_research']), ('zh', 2))
            manager.save_global({'indicator_research': {'excel_language':'both','excel_decimal_places':4}})
            self.assertEqual(validate_research_excel_options(manager.effective()['indicator_research']), ('both', 4))
            for lang, digits in [('bad', 2), ('zh', -1), ('zh', 16), ('zh', True), ('zh', 2.5)]:
                with self.assertRaises(ValueError):
                    manager.save_global({'indicator_research': {'excel_language':lang,'excel_decimal_places':digits}})
            env = Path(tmp)/'override.json'
            env.write_text(json.dumps({'indicator_research': {'excel_language':'en','excel_decimal_places':0}}),encoding='utf-8')
            self.assertEqual(validate_research_excel_options(manager.effective(env)['indicator_research']), ('en', 0))

    def test_three_languages_precision_and_fallback(self):
        from backend.research.indicator_research import _xlsx_header
        config = dict(symbols='2330.TW', start='2020-01-02', end='2020-01-06', basis='adjusted')
        specs = [('我的公式','=C10001/3')]
        frame = pd.DataFrame([['2020-01-02','2330.TW',123.456789,120.,125.,119.,100]], columns=FORMULA_HEADERS[:7])
        records = [dict(symbol='2330.TW', frame=frame, audit={'missing_dates':[]}, error='')]
        with tempfile.TemporaryDirectory() as tmp:
            for language, digits, info, header, basis in (
                ('zh',2,'資料資訊','收盤價','還原價格'),
                ('en',0,'Info','Close','adjusted'),
                ('both',4,'資料資訊 (Info)','收盤價 (Close)','還原價格 (adjusted)'),
            ):
                with self.subTest(language=language):
                    env = Path(tmp)/f'{language}.xlsx'
                    save_formula_environment(env, config, specs, excel_options=(language,digits))
                    self.assertEqual(load_formula_environment(env), (config,specs))
                    result = save_formula_export(records,tmp,{'price_basis':'adjusted','excel_language':language,'excel_decimal_places':digits},specs)
                    wb = load_workbook(Path(result['directory'])/'research_data.xlsx')
                    try:
                        self.assertEqual(wb[info]['B5'].value,basis)
                        if language != 'en':
                            self.assertIn('重新計算',wb[info]['B3'].value)
                            self.assertIn('缺漏日',wb[info]['B6'].value)
                        sheet = wb['0001_2330.TW']
                        self.assertEqual(sheet['C1'].value,header)
                        self.assertEqual(sheet['I1'].value,'我的公式')
                        self.assertEqual(sheet['C2'].value,123.456789)
                        self.assertEqual(sheet['I2'].value,'=IF(COUNTIF($H2:$H2,1)=1,C2/3,"")')
                        expected = '0' if digits == 0 else '0.'+'0'*digits
                        self.assertEqual(sheet['C2'].number_format,expected)
                        self.assertEqual(sheet['I2'].number_format,expected)
                        self.assertEqual(sheet['G2'].number_format,'0')
                        self.assertEqual(sheet['H2'].number_format,'0')
                        self.assertEqual(sheet['A2'].number_format,'yyyy-mm-dd')
                        self.assertEqual(result['excel_decimal_places'],digits)
                        self.assertEqual(_xlsx_header('Untranslated',language),'Untranslated')
                    finally:
                        wb.close()

    def test_market_export_headers(self):
        from unittest.mock import patch
        from backend.storage import market_excel_export as market
        batches = pd.DataFrame([dict(batch_id='batch', instrument_id='2330', source='test', validation_status='valid')])
        instrument = dict(symbol='2330.TW', instrument_id='2330', timezone='Asia/Taipei', market='TWSE', currency='TWD')
        provenance = dict(source='test', source_symbol='2330.TW', price_basis='raw', volume_unit='shares', retrieved_at='2020-01-02')
        frame = pd.DataFrame([dict(timestamp=pd.Timestamp('2020-01-02T05:30:00Z'), interval='1d',
                                   instrument_id='2330', open=9., high=11., low=8., close=10., volume=100.)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'market.xlsx'
            with patch.multiple(market, list_batches=lambda **kw: batches,
                                query_instrument=lambda *args: instrument,
                                query_provenance=lambda *args: provenance,
                                query_market_data=lambda **kw: frame):
                market.export_market_excel(path, 'batch')
            wb = load_workbook(path)
            try:
                self.assertEqual([c.value for c in wb['原始行情'][1]],
                                 ['股票代碼','交易日期','開盤價','最高價','最低價','收盤價','成交量',
                                  'UTC 時間','資料週期','商品識別碼','批次識別碼'])
                self.assertEqual(wb['原始行情']['F2'].value, 10)
                self.assertEqual(wb['資料資訊']['A1'].value, '項目')
            finally:
                wb.close()

if __name__ == '__main__':
    unittest.main()
