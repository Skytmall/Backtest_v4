import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
import pandas as pd
from openpyxl import load_workbook
from openpyxl.chart import LineChart, Reference
from backend.research.indicator_research import save_formula_export
from backend.research.xlsx_safe_update import update_existing, _parts

class SafeUpdateTests(unittest.TestCase):
    def test_preserve_and_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            def generate(value, day='2025-01-03'):
                records=[]
                for symbol in ('2330.TW','2317.TW'):
                    frame=pd.DataFrame({'Date':['2025-01-02',day],'Symbol':[symbol]*2,'Close':[value,value+1],'Open':[value]*2,'High':[value+2]*2,'Low':[value-1]*2,'Volume':[100,200]})
                    records.append(dict(symbol=symbol,frame=frame,audit={'missing_dates':[]},error=''))
                m=save_formula_export(records,d,{'price_basis':'raw','excel_language':'zh','excel_decimal_places':2}, [('MA','=C10001')])
                return Path(m['directory'])/'research_data.xlsx',m
            old,_=generate(10); new,m=generate(20)
            w=load_workbook(old); s=w.create_sheet('User');s['A1']='=\'0001_2330.TW\'!C2';s['B1']=5;s['B2']=7
            c=LineChart();c.add_data(Reference(s,min_col=2,min_row=1,max_row=2));s.add_chart(c,'D1')
            w['0001_2330.TW']['K2']='=C2*2';w.save(old);w.close()
            before=old.read_bytes()
            with ZipFile(old) as z: parts={n:z.read(n) for n in z.namelist()}; selected=_parts(z)['0001_2330.TW']
            result=update_existing(old,new,['0001_2330.TW'],m)
            self.assertEqual(Path(result['backup_xlsx']).read_bytes(),before)
            with ZipFile(old) as z:
                self.assertEqual(set(z.namelist()),set(parts))
                for n,v in parts.items():
                    if n!=selected:self.assertEqual(z.read(n),v,n)
            w=load_workbook(old);self.assertEqual(w['0001_2330.TW']['C2'].value,20);self.assertEqual(w['0001_2330.TW']['K2'].value,'=C2*2');self.assertEqual(w['0002_2317.TW']['C2'].value,10);w.close()
            bad,bm=generate(30,'2025-01-06'); before=old.read_bytes()
            with self.assertRaises(ValueError):update_existing(old,bad,['0001_2330.TW'],bm)
            self.assertEqual(old.read_bytes(),before)
            with self.assertRaises(ValueError):update_existing(old,new,['User'],m)
            self.assertEqual(old.read_bytes(),before)

if __name__=='__main__':unittest.main()
