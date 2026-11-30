import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
from backend.research.indicator_research import (save_formula_export,save_formula_environment,load_formula_environment,validate_formula_specs,research_task)
from backend.research.formula_values import calculate_values, compile_formula

SPECS=[('Forward_1D','=C10002/C10001-1'),('RSV_2','=IF(MAX(E10000:E10001)=MIN(F10000:F10001),"",100*(C10001-MIN(F10000:F10001))/(MAX(E10000:E10001)-MIN(F10000:F10001)))'),('STD','=STDEV.S(C10000:C10001)')]
META={'price_basis':'raw','excel_language':'en','excel_decimal_places':2}

def record():
    return {'symbol':'2330.TW','frame':pd.DataFrame({'Date':['2025-01-02','2025-01-03','2025-01-07','2025-01-08'],'Close':[10.,11.,12.,13.],'Open':[9.,10.,11.,12.],'High':[12.,13.,14.,15.],'Low':[8.,9.,10.,11.],'Volume':[100,200,300,400]}),'audit':{'missing_dates':['2025-01-06']},'error':''}

class FastValuesTests(unittest.TestCase):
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
    def test_task_policy(self):
        with patch('backend.research.indicator_research.build_observations',side_effect=ValueError('invalid data')):
            args=('2330.TW',None,record()['audit'],(),(),'raw',True,'numpy')
            self.assertIsNone(research_task(*args,'skip_annotated')['frame'])
            with self.assertRaises(ValueError): research_task(*args,'strict')

if __name__=='__main__':unittest.main()
