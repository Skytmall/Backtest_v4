import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch
import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.workbook.properties import CalcProperties
from backend.research.indicator_research import (save_formula_export,save_formula_environment,load_formula_environment,validate_formula_specs,research_task)
from backend.research.formula_values import calculate_values, compile_formula
from backend.research.xlsx_values import convert_xlsx_values, CachedValuesUnavailable

SPECS=[('Forward_1D','=C10002/C10001-1'),('RSV_2','=IF(MAX(E10000:E10001)=MIN(F10000:F10001),"",100*(C10001-MIN(F10000:F10001))/(MAX(E10000:E10001)-MIN(F10000:F10001)))'),('STD','=STDEV.S(C10000:C10001)')]
META={'price_basis':'raw','excel_language':'en','excel_decimal_places':2}

def record():
    return {'symbol':'2330.TW','frame':pd.DataFrame({'Date':['2025-01-02','2025-01-03','2025-01-07','2025-01-08'],'Close':[10.,11.,12.,13.],'Open':[9.,10.,11.,12.],'High':[12.,13.,14.,15.],'Low':[8.,9.,10.,11.],'Volume':[100,200,300,400]}),'audit':{'missing_dates':['2025-01-06']},'error':''}

class FastValuesTests(unittest.TestCase):
    def test_direct_all_backends_and_guards(self):
        with tempfile.TemporaryDirectory() as d:
            prior=None
            for backend in ('python','numpy','numba'):
                m=save_formula_export([record()],d,META,SPECS,values_only=True,backend=backend)
                self.assertEqual(m['implementation'],backend+'_formula_values')
                self.assertEqual(m['common_valid_rows'],0)
                w=load_workbook(Path(m['directory'])/'research_data.xlsx')
                try:
                    sheet=w['0001_2330.TW']; rows=list(sheet.values)
                    self.assertAlmostEqual(sheet['I2'].value,0.1)
                    self.assertIsNone(sheet['I3'].value)
                    self.assertIsNone(sheet['C4'].value)
                    self.assertEqual(sheet['H4'].value,0)
                    self.assertIsNone(sheet['J5'].value)
                    self.assertAlmostEqual(sheet['J3'].value,60.)
                    self.assertAlmostEqual(sheet['K3'].value,2**-0.5)
                    self.assertEqual(sheet['C2'].number_format,'0.00')
                    self.assertTrue(all(c.data_type!='f' for s in w for row in s for c in row))
                    if prior is not None:
                        for a,b in zip(prior,rows):
                            for x,y in zip(a,b):
                                if isinstance(x,float): self.assertAlmostEqual(x,y,places=12)
                                else: self.assertEqual(x,y)
                    prior=rows
                finally: w.close()
    def test_formula_errors_and_unsupported(self):
        data=np.ones((4,5)); mask=np.ones(4,dtype=bool)
        for b in ('python','numpy','numba'):
            with self.assertRaises(ValueError): calculate_values(data,mask,[('x','=C10001/0',0,0)],10001,b)
            val=calculate_values(data,mask,[('x','=IFERROR(C10001/0,2)',0,0)],10001,b)[0]
            np.testing.assert_array_equal(val,np.full(4,2.))
            blank=calculate_values(data,mask,[('x','=IF(C10001=1,"",3)',0,0)],10001,b)[0]
            self.assertTrue(np.isnan(blank).all())
        with self.assertRaises(ValueError): compile_formula('=CORREL(C10000:C10001,D10000:D10001)',10001)
    def test_environment_versions_and_languages(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'env.xlsx'; old={'symbols':'2330.TW','start':'2025-01-02','end':'2025-01-08','basis':'raw'}
            new={**old,'output_mode':'values','data_source':'yfinance / TWSE 日線','computing_snapshot':'{"backend":"numba"}'}
            for lang in ('en','zh','both'):
                for cfg in (old,new):
                    save_formula_environment(p,cfg,SPECS,excel_options=(lang,2))
                    self.assertEqual(load_formula_environment(p),(cfg,SPECS))
    def test_uncached_native_conversion_no_excel(self):
        with tempfile.TemporaryDirectory() as d:
            m=save_formula_export([record()],d,META,SPECS); source=Path(m['directory'])/'research_data.xlsx'
            before=source.read_bytes(); out=Path(d)/'converted.xlsx'
            convert_xlsx_values(source,out,backend='numpy',allow_excel=False)
            self.assertEqual(source.read_bytes(),before)
            w=load_workbook(out)
            try:
                self.assertAlmostEqual(w['0001_2330.TW']['I2'].value,0.1)
                self.assertIsNone(w['0001_2330.TW']['I3'].value)
                self.assertTrue(all(c.data_type!='f' for s in w for row in s for c in row))
            finally:w.close()
            w=load_workbook(source);w['0001_2330.TW']['I2']='=C2*3';w.save(source);w.close()
            bad=Path(d)/'bad.xlsx';before=source.read_bytes()
            with self.assertRaises(CachedValuesUnavailable):convert_xlsx_values(source,bad,backend='numpy',allow_excel=False)
            self.assertFalse(bad.exists());self.assertEqual(source.read_bytes(),before)
    def test_cached_conversion_chart_chain_and_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'a.xlsx'; out=Path(d)/'out.xlsx'; base=Path(d)/'base.xlsx'
            w=Workbook();w.calculation=CalcProperties(calcMode='auto',fullCalcOnLoad=False,forceFullCalc=False)
            s=w.active;s['A1']='=2+3';s['A1'].number_format='0.00';s['A2']=7
            s['B1']='=""'; s['C1']='=TRUE()';s['D1']='=1/0';
            chart=LineChart();chart.add_data(Reference(s,min_col=1,min_row=1,max_row=2));s.add_chart(chart,'F1')
            w.save(base);w.close()
            with ZipFile(base) as old,ZipFile(source,'w') as new:
                for info in old.infolist():
                    data=old.read(info.filename)
                    if info.filename=='xl/worksheets/sheet1.xml':
                        data=data.replace(b'<f>2+3</f><v></v>',b'<f>2+3</f><v>5</v>').replace(b'<c r="B1"><f>""</f><v></v>',b'<c r="B1" t="str"><f>""</f><v></v>').replace(b'<c r="C1"><f>TRUE()</f><v></v>',b'<c r="C1" t="b"><f>TRUE()</f><v>1</v>').replace(b'<c r="D1"><f>1/0</f><v></v>',b'<c r="D1" t="e"><f>1/0</f><v>#DIV/0!</v>')
                    if info.filename=='xl/_rels/workbook.xml.rels':
                        data=data.replace(b'</Relationships>',b'<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/calcChain" Target="calcChain.xml" Id="rId99"/></Relationships>')
                    if info.filename=='[Content_Types].xml':
                        data=data.replace(b'</Types>',b'<Override PartName="/xl/calcChain.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.calcChain+xml"/></Types>')
                    new.writestr(info,data)
                new.writestr('xl/calcChain.xml',b'<calcChain xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><c r="A1" i="1"/></calcChain>')
            before=source.read_bytes();convert_xlsx_values(source,out,allow_excel=False)
            self.assertEqual(source.read_bytes(),before)
            with ZipFile(source) as a,ZipFile(out) as b:
                self.assertNotIn('xl/calcChain.xml',b.namelist())
                for n in a.namelist():
                    if n.startswith('xl/charts/') or n.startswith('xl/drawings/'):
                        self.assertEqual(a.read(n),b.read(n))
            w=load_workbook(out)
            try:
                self.assertEqual(w.active['A1'].value,5);self.assertEqual(w.active['A1'].number_format,'0.00')
                self.assertIsNone(w.active['B1'].value);self.assertEqual(w.active['C1'].value,True);self.assertEqual(w.active['D1'].value,'#DIV/0!')
                self.assertEqual(len(w.active._charts),1)
            finally:w.close()
            fail=Path(d)/'missing.xlsx'
            with self.assertRaises(CachedValuesUnavailable):convert_xlsx_values(base,fail,allow_excel=False)
            self.assertFalse(fail.exists())
    def test_task_policy(self):
        with patch('backend.research.indicator_research.build_observations',return_value=record()['frame']):
            args=('2330.TW',None,record()['audit'],(),(),'raw',True,'numpy')
            specs=validate_formula_specs([('bad','=C10001/0')])
            self.assertIsNone(research_task(*args,'skip_annotated',specs)['frame'])
            with self.assertRaises(ValueError):research_task(*args,'strict',specs)

if __name__=='__main__':unittest.main()
