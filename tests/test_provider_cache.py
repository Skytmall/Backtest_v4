import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from backend.market.provider_cache import DailyCache, cache_inventory, clear_cache


def fixture(left,right):
    idx = pd.bdate_range(left, pd.Timestamp(right)-pd.Timedelta(days=1))
    value = [float(d.day + 100) for d in idx]
    return pd.DataFrame({"open":value,"high":value,"low":value,"close":value,
        "volume":[100]*len(idx),"adj close":value},index=idx)


def clean(frame,left,right):
    return frame.index.equals(fixture(left,right).index) and not frame.isna().any().any()


def write_worker(args):
    path,i = args
    c = DailyCache(path,f"{i}.TW","test")
    a,b = "2020-01-01","2020-01-10"
    data = c.obtain(a,b,fixture,clean)
    c.remember(data,a,b)
    return c.audit["stored"]


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"market.sqlite3"
        self.a,self.b = "2020-01-01","2020-02-01"

    def cache(self):
        return DailyCache(self.path,"2330.TW","test")

    def seed(self):
        c = self.cache()
        raw = c.obtain(self.a,self.b,fixture,clean)
        c.remember(raw,self.a,self.b)
        self.assertTrue(c.audit["stored"])
        return raw

    def test_persistent_hit_and_subset(self):
        raw = self.seed()
        c = self.cache()
        result = c.obtain("2020-01-10","2020-01-20",lambda *_: self.fail("network"),clean)
        self.assertTrue(c.audit["hit"])
        pd.testing.assert_frame_equal(result,raw.loc["2020-01-10":"2020-01-19"],check_freq=False)

    def test_incremental_and_revision(self):
        self.seed()
        c = self.cache()
        end = "2020-02-15"
        result = c.obtain(self.a,end,fixture,clean)
        self.assertTrue(c.audit["incremental"])
        self.assertEqual(len(c.audit["requests"]),1)
        self.assertGreater(c.audit["requests"][0][0],self.a)
        pd.testing.assert_frame_equal(result,fixture(self.a,end),check_freq=False)
        c.remember(result,self.a,end)
        c = self.cache()
        def revised(a,b):
            return fixture(a,b)+1
        final = "2020-03-01"
        result = c.obtain(self.a,final,revised,clean)
        self.assertTrue(c.audit["revision_detected"])
        pd.testing.assert_frame_equal(result,revised(self.a,final),check_freq=False)
        c.remember(result,self.a,final)
        c = self.cache()
        result = c.obtain(self.a,self.b,lambda *_: self.fail("network"),clean)
        pd.testing.assert_frame_equal(result,revised(self.a,self.b),check_freq=False)

    def test_force_and_clear(self):
        self.seed()
        c = self.cache()
        c.obtain(self.a,self.b,fixture,clean,force=True)
        self.assertEqual(len(c.audit["requests"]),1)
        self.assertEqual(len(cache_inventory(self.path)),1)
        clear_cache(self.path)
        self.assertEqual(cache_inventory(self.path),[])

    def test_partial_extension_falls_back(self):
        self.seed()
        c = self.cache()
        end = "2020-02-15"
        def incomplete(a,b):
            result=fixture(a,b)
            return result if a==self.a else result.iloc[:-1]
        actual = c.obtain(self.a,end,incomplete,clean)
        self.assertIn("extension_fallback",c.audit)
        pd.testing.assert_frame_equal(actual,fixture(self.a,end))

    def test_parallel_writes(self):
        for count in (8,12,16):
            path = self.path.with_name(f"parallel-{count}.sqlite3")
            with ProcessPoolExecutor(max_workers=count) as pool:
                self.assertTrue(all(pool.map(write_worker,[(path,i) for i in range(count)])))
            self.assertEqual(len(cache_inventory(path)),count)


class ProviderIntegrationTests(unittest.TestCase):
    def test_public_download_cache_and_retry(self):
        from datetime import date
        from unittest.mock import patch
        from backend.market.yfinance_backtest import download_twse_snapshot
        from backend.market.yfinance_backtest import YFinanceDataError
        days = pd.date_range('2020-01-06','2020-01-09')
        calendar = {'days':{d.strftime('%Y-%m-%d'):{'status':'trading'} for d in days}}
        raw = fixture('2020-01-06','2020-01-10')
        raw.columns = pd.MultiIndex.from_tuples([(c.title(),'2330.TW') for c in raw.columns])
        def adapt(frame,*args,**kwargs):
            out=frame.copy()
            out['trading_date']=out['timestamp'].dt.tz_convert('Asia/Taipei').dt.strftime('%Y-%m-%d')
            return out
        with tempfile.TemporaryDirectory() as folder, patch('backend.market.yfinance_backtest.fetch_market_calendar',return_value=calendar), patch('backend.market.yfinance_backtest.prepare_daily_backtest_bars',side_effect=adapt), patch('yfinance.download',return_value=raw) as download:
            path=Path(folder)/'test.sqlite3'
            options=dict(cache_path=path, today=lambda:date(2020,2,1))
            a,b=date(2020,1,6),date(2020,1,9)
            baseline,_=download_twse_snapshot('2330.TW',a,b,include_adjusted_close=True,today=options['today'])
            first,audit=download_twse_snapshot('2330.TW',a,b,include_adjusted_close=True,**options)
            self.assertTrue(audit['provider_cache']['stored'])
            second,audit=download_twse_snapshot('2330.TW',a,b,include_adjusted_close=True,**options)
            self.assertTrue(audit['provider_cache']['hit'])
            self.assertEqual(download.call_count,2)
            pd.testing.assert_frame_equal(baseline,first)
            pd.testing.assert_frame_equal(first,second)
            clear_cache(path)
            download.reset_mock()
            download.side_effect=[raw.iloc[:-1],raw]
            result,audit=download_twse_snapshot('2330.TW',a,b,missing_data_policy='retry_then_skip_annotated',**options)
            self.assertEqual(download.call_count,2)
            self.assertEqual(audit['retry_count'],1)
            self.assertTrue(audit['provider_cache']['forced_refresh'])
            self.assertTrue(audit['data_complete'])
            clear_cache(path)
            download.side_effect=None
            download.return_value=raw.iloc[:-1]
            with self.assertRaises(YFinanceDataError):
                download_twse_snapshot('2330.TW',a,b,**options)
            self.assertEqual(cache_inventory(path),[])
