from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from openpyxl import Workbook, load_workbook
import pandas as pd
from backend.research.xlsx_values import convert_xlsx_values, _PS
from backend.research.indicator_research import save_formula_export


class Value2Tests(TestCase):
    def test_conversion_uses_private_copy_and_publishes_only_on_success(self):
        with TemporaryDirectory() as folder:
            src=Path(folder)/'source.xlsx'; dst=Path(folder)/'values.xlsx'
            w=Workbook(); w.active['A1']='=2+3'; w.active['A1'].number_format='0.00'; w.save(src); w.close()
            before=src.read_bytes()
            def fake_excel(copy, phase, columns, counts):
                self.assertNotEqual(copy,src)
                w=load_workbook(copy); w.active['A1']=5; w.save(copy); w.close()
            with patch('backend.research.xlsx_values._excel_values',side_effect=fake_excel) as mock:
                self.assertEqual(convert_xlsx_values(src,dst),dst)
                mock.assert_called_once()
            self.assertEqual(src.read_bytes(),before)
            w=load_workbook(dst); self.assertEqual(w.active['A1'].value,5); self.assertEqual(w.active['A1'].number_format,'0.00'); w.close()
            dst.unlink()
            with patch('backend.research.xlsx_values._excel_values',side_effect=RuntimeError('Excel failed')):
                with self.assertRaises(RuntimeError): convert_xlsx_values(src,dst)
            self.assertFalse(dst.exists()); self.assertEqual(src.read_bytes(),before)
            self.assertEqual(list(Path(folder).iterdir()),[src])

    def test_new_values_uses_same_converter(self):
        with TemporaryDirectory() as folder:
            record={'symbol':'2330.TW','frame':pd.DataFrame({'Date':['2025-01-02','2025-01-03'],'Close':[10.,11.],'Open':[9.,10.],'High':[12.,13.],'Low':[8.,9.],'Volume':[100,200]}),'audit':{'missing_dates':[]},'error':''}
            meta={'price_basis':'raw','excel_language':'en','excel_decimal_places':2}
            def fake_excel(copy, phase, columns, counts):
                w=load_workbook(copy); ws=w['0001_2330.TW']; self.assertEqual(ws['I2'].data_type,'f')
                ws['I2']=1.0; ws['I3']=None; ws['J2']=True; ws['J3']=False
                counts[ws.title]=1; w.save(copy); w.close()
            with patch('backend.research.xlsx_values._excel_values',side_effect=fake_excel) as mock:
                result=save_formula_export([record],folder,meta,[('x','=C10002/C10001-1')],values_only=True)
                mock.assert_called_once()
            self.assertEqual(result['common_valid_rows'],1)
            self.assertEqual(result['implementation'],'excel_full_rebuild_value2')
            self.assertGreaterEqual(result['conversion_elapsed_seconds'],0)
            w=load_workbook(Path(result['directory'])/'research_data.xlsx'); self.assertEqual(w['0001_2330.TW']['I2'].value,1); w.close()

    def test_native_operation_order(self):
        self.assertLess(_PS.index('CalculateFullRebuild()'),_PS.index('$range.Value2 = $range.Value2'))
        self.assertLess(_PS.index('$range.Value2 = $range.Value2'),_PS.index('$wb.Save()'))
        self.assertNotIn('PasteSpecial',_PS)
