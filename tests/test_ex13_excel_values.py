"""Cross-platform tests: emulate Excel's saved cache, do not claim real COM execution."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
from openpyxl import Workbook, load_workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.workbook.properties import CalcProperties
import pandas as pd
from backend.research.xlsx_values import (convert_xlsx_values, CachedValuesUnavailable,
    _strip_cached, _reset_calculation, _PS)
from backend.research.indicator_research import save_formula_export


def replace_archive(path, transform, extra=()):
    temp = path.with_suffix('.tmp')
    with ZipFile(path) as old, ZipFile(temp,'w') as new:
        for info in old.infolist():
            new.writestr(info, transform(info.filename,old.read(info.filename)))
        for name,data in extra: new.writestr(name,data)
    temp.replace(path)


def example(path):
    w=Workbook(); w.calculation=CalcProperties(calcMode='manual', fullCalcOnLoad=True, forceFullCalc=True)
    s=w.active; s['A1']='=2+3'; s['A1'].number_format='0.00'; s['A2']=7
    s['B1']='=""'; s['C1']='=TRUE()'; s['D1']='=1/0'; s['E1']='=" a & b "'
    chart=LineChart(); chart.add_data(Reference(s,min_col=1,min_row=1,max_row=2)); s.add_chart(chart,'F1')
    w.save(path); w.close()


def calculate_fixture(path, numeric=b'5'):
    def transform(name,data):
        if name=='xl/worksheets/sheet1.xml':
            return (data.replace(b'<f>2+3</f><v></v>',b'<f>2+3</f><v>'+numeric+b'</v>')
                .replace(b'<c r="B1"><f>""</f><v></v>',b'<c r="B1" t="str"><f>""</f><v></v>')
                .replace(b'<c r="C1"><f>TRUE()</f><v></v>',b'<c r="C1" t="b"><f>TRUE()</f><v>1</v>')
                .replace(b'<c r="D1"><f>1/0</f><v></v>',b'<c r="D1" t="e"><f>1/0</f><v>#DIV/0!</v>')
                .replace(b'<c r="E1"><f>" a &amp; b "</f><v></v>',b'<c r="E1" t="str"><f>" a &amp; b "</f><v> a &amp; b </v>'))
        if name=='xl/_rels/workbook.xml.rels':
            return data.replace(b'</Relationships>',b'<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/calcChain" Target="calcChain.xml" Id="rId99"/></Relationships>')
        if name=='[Content_Types].xml':
            return data.replace(b'</Types>',b'<Override PartName="/xl/calcChain.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.calcChain+xml"/></Types>')
        return data
    replace_archive(path,transform,[('xl/calcChain.xml',b'<calcChain xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><c r="A1" i="1"/></calcChain>')])


class ExcelValuesTests(TestCase):
    def test_recalculate_even_when_source_has_cache(self):
        with TemporaryDirectory() as d:
            source=Path(d)/'source.xlsx'; out=Path(d)/'out.xlsx'; example(source)
            # Seed a stale cache to prove that it is not used directly.
            calculate_fixture(source,b'999')
            before=source.read_bytes(); phases=[]
            def recalc(copy):
                self.assertNotEqual(copy,source)
                replace_archive(copy,lambda n,x:x.replace(b'<v>999</v>',b'<v>5</v>') if n=='xl/worksheets/sheet1.xml' else x)
            with patch('backend.research.xlsx_values._recalculate_with_excel',side_effect=recalc) as mock:
                self.assertEqual(convert_xlsx_values(source,out,phase=phases.append),out)
                mock.assert_called_once()
            self.assertEqual(source.read_bytes(),before)
            self.assertTrue(any('快取轉數值' in text for text in phases))
            with ZipFile(source) as a,ZipFile(out) as b:
                self.assertNotIn('xl/calcChain.xml',b.namelist())
                for n in a.namelist():
                    if n.startswith('xl/charts/') or n.startswith('xl/drawings/'):
                        self.assertEqual(a.read(n),b.read(n))
                self.assertNotIn(b'<f>',b.read('xl/worksheets/sheet1.xml'))
            w=load_workbook(out)
            try:
                s=w.active; self.assertEqual(s['A1'].value,5); self.assertEqual(s['A1'].number_format,'0.00')
                self.assertIn(s['B1'].value,('',None)); self.assertEqual(s['C1'].value,True)
                self.assertEqual(s['D1'].value,'#DIV/0!'); self.assertEqual(s['D1'].data_type,'e')
                self.assertEqual(s['E1'].value,' a & b '); self.assertEqual(len(s._charts),1)
                self.assertEqual(w.calculation.calcMode,'auto'); self.assertFalse(w.calculation.fullCalcOnLoad)
                self.assertTrue(all(c.data_type!='f' for ws in w for row in ws for c in row))
            finally: w.close()

    def test_missing_cache_or_excel_failure_never_publish(self):
        with TemporaryDirectory() as d:
            source=Path(d)/'source.xlsx'; out=Path(d)/'out.xlsx'; example(source); before=source.read_bytes()
            for effect, expected in [(lambda p:None,CachedValuesUnavailable),(RuntimeError('Excel failed'),RuntimeError)]:
                with patch('backend.research.xlsx_values._recalculate_with_excel',side_effect=effect) as mock:
                    with self.assertRaises(expected): convert_xlsx_values(source,out)
                    mock.assert_called_once()
                self.assertFalse(out.exists()); self.assertEqual(source.read_bytes(),before)
                self.assertEqual(list(Path(d).iterdir()),[source])

    def test_reject_incomplete_and_special_formulas(self):
        ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        xml=f'<workbook xmlns="{ns}"><calcPr calcCompleted="0"/></workbook>'.encode()
        with self.assertRaises(CachedValuesUnavailable): _reset_calculation(xml)
        xml=f'<worksheet xmlns="{ns}"><sheetData><row><c r="A1"><f t="array" ref="A1:A2">1</f><v>1</v></c></row></sheetData></worksheet>'.encode()
        with self.assertRaises(CachedValuesUnavailable): _strip_cached(xml)
        xml=f'<worksheet xmlns="{ns}"><sheetData><row><c r="A1"><f t="shared" si="0" ref="A1:A2">1</f><v>1</v></c></row><row><c r="A2"><f t="shared" si="0"/><v>2</v></c></row></sheetData></worksheet>'.encode()
        frozen=_strip_cached(xml); self.assertNotIn(b'<f',frozen); self.assertIn(b'<v>2</v>',frozen)

    def test_new_values_uses_excel_and_preserves_formula_mode(self):
        record={'symbol':'2330.TW','frame':pd.DataFrame({'Date':['2025-01-02','2025-01-03'],'Close':[10.,11.],'Open':[9.,10.],'High':[12.,13.],'Low':[8.,9.],'Volume':[100,200]}),'audit':{'missing_dates':[]},'error':''}
        meta={'price_basis':'raw','excel_language':'en','excel_decimal_places':2}
        specs=[('RSV_2','=IF(MAX(E10000:E10001)=MIN(F10000:F10001),"",100*(C10001-MIN(F10000:F10001))/(MAX(E10000:E10001)-MIN(F10000:F10001)))')]
        def recalc(copy):
            w=load_workbook(copy)
            try: self.assertIn('MAX',w['0001_2330.TW']['I3'].value)
            finally: w.close()
            # Emulate Excel saved values, including CommonValid booleans.
            import re
            def transform(n,data):
                if n!='xl/worksheets/sheet2.xml': return data
                data=re.sub(rb'(<c r="I3"[^>]*><f>.*?</f>)<v></v>',rb'\g<1><v>60</v>',data)
                for row,val in ((2,b'0'),(3,b'1')):
                    data=re.sub(rb'(<c r="J'+str(row).encode()+rb'"[^>]*)(><f>.*?</f>)<v></v>',rb'\g<1> t="b"\g<2><v>'+val+b'</v>',data)
                return data
            replace_archive(copy,transform)
        with TemporaryDirectory() as d,patch('backend.research.xlsx_values._recalculate_with_excel',side_effect=recalc) as mock:
            formula=save_formula_export([record],d,meta,specs)
            mock.assert_not_called()
            self.assertEqual(formula['formula_calculation'],'pending_excel')
            values=save_formula_export([record],d,meta,specs,values_only=True)
            mock.assert_called_once(); self.assertEqual(values['implementation'],'excel_full_rebuild_xml_values')
            self.assertEqual(values['formula_calculation'],'values_only'); self.assertEqual(values['common_valid_rows'],1); self.assertGreaterEqual(values['conversion_elapsed_seconds'],0)
            w=load_workbook(Path(values['directory'])/'research_data.xlsx')
            try:
                self.assertEqual(w['0001_2330.TW']['I3'].value,60)
                self.assertTrue(w['0001_2330.TW']['J3'].value)
                self.assertTrue(all(c.data_type!='f' for ws in w for row in ws for c in row))
            finally:w.close()

    def test_com_script_only_calculates_and_saves(self):
        self.assertEqual(_PS.count('CalculateFullRebuild()'),1)
        self.assertIn('CalculationState',_PS); self.assertIn('$wb.Save()',_PS)
        self.assertNotIn('PasteSpecial',_PS); self.assertNotIn('UsedRange',_PS)
