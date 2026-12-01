import numpy as np
import pandas as pd
from backend.backtest.indicator_snapshot import calculated_columns, snapshot, indicator_frame, timestamp_ns, TIME_KEYS
from backend.strategies.ma_strategy import MAStrategy
from backend.strategies.kd_strategy import KDStrategy
from backend.strategies.macd_strategy import MACDStrategy
from backend.strategies.rsi_strategy import RSIStrategy


def test_snapshot():
    n = 100
    dates = pd.date_range("2025-01-01", periods=n, tz="Asia/Taipei")
    close = 100 + np.arange(n) / 2 + np.sin(np.arange(n)) * 5
    history = pd.DataFrame({"Open": close, "High": close+2, "Low": close-2, "Close": close})
    expected = [(MAStrategy(), {"MA_SHORT", "MA_LONG"}), (KDStrategy(), {"RSV", "K", "D"}),
                (MACDStrategy(), {"DIF", "DEA", "MACD_HIST"}), (RSIStrategy(), {"RSI"})]
    for strategy, names in expected:
        indicators = strategy.generate_indicators(history)
        columns = calculated_columns(indicators, history.columns)
        assert set(columns) == names, (strategy.name, columns.keys())
        result = snapshot(columns, timestamp_ns(dates), timestamp_ns(dates + pd.Timedelta(hours=5)))
        assert set(result) == names | set(TIME_KEYS)
        for name in names:
            np.testing.assert_array_equal(result[name], indicators[name].to_numpy(dtype=np.float64))
            assert not result[name].flags.writeable
            try:
                result[name].setflags(write=True)
            except ValueError:
                pass
            else:
                raise AssertionError("mutable indicator array")
        np.testing.assert_array_equal(result["timestamp_ns"], timestamp_ns(dates))
        assert len(indicator_frame(result)) == n
    assert snapshot({}, timestamp_ns(dates), timestamp_ns(dates)) is None
    print("Indicator snapshot PASS (MA/KD/MACD/RSI)")


def test_duckdb():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from decimal import Decimal
    from types import SimpleNamespace as S
    import pickle
    import duckdb
    from backend.backtest.backtest_runner import BacktestResult, BacktestSummary
    from backend.backtest.numerical.numerical_full_result import NumericalFullResult
    from backend.research.batch_duckdb import write_database, read_database, restore_result, read_indicators
    t = pd.date_range("2025-01-01", periods=3, tz="UTC")
    data = snapshot({"K": np.array([np.nan, 12.345678901234567, 50.0]), "D": np.array([np.nan, np.nan, 41.0])}, timestamp_ns(t), timestamp_ns(t+pd.Timedelta(hours=5)))
    summary = BacktestSummary(performance={"equity_points": 3}, final_cash=Decimal("1000"), final_positions={}, order_count=0, fill_count=0, rejection_count=0, pending_order_count=0)
    details = {"order_meta": np.empty((0,3),dtype=np.int64), "order_quantities": np.empty(0), "fill_meta": np.empty((0,3),dtype=np.int64), "fill_values": np.empty((0,4)), "rejection_meta": np.empty((0,3),dtype=np.int64), "pending_order_ids": np.empty(0,dtype=np.int64), "equity_times": timestamp_ns(t), "equity_values": np.full((3,2),1000.0)}
    full = NumericalFullResult(instrument_id="TEST", terminal_open_at=int(timestamp_ns(t)[-1]), summary=summary, details=details, indicator_data=data)
    legacy = BacktestResult(orders=(), fills=(), rejections=(), pending_orders=(), equity_curve=pd.DataFrame({"as_of": t, "cash": [Decimal("1000")]*3, "equity": [Decimal("1000")]*3}), final_cash=Decimal("1000"), final_positions={}, indicator_data=data)
    for key in data:
        np.testing.assert_array_equal(pickle.loads(pickle.dumps(full)).indicator_data[key],data[key])
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"result.duckdb"
        csv = Path(tmp)/"results.csv"
        pd.DataFrame({"task_id": ["one","two","three"], "metric": [1,2,3]}).to_csv(csv,index=False)
        records = [S(task_id=k, success=True, result=v) for k,v in [("one",full),("two",legacy),("three",summary)]]
        write_database(path,csv,{"test":True},records,["metric"])
        assert len(read_database(path)[0]) == 3
        for task in ("one","two"):
            for saved in (read_indicators(path,task),restore_result(path,task).indicator_data):
                for name in data:
                    np.testing.assert_array_equal(saved[name],data[name])
        assert read_indicators(path,"three") is None
        assert read_indicators(path,"missing") is None
        assert isinstance(restore_result(path,"three"),BacktestSummary)
        # Old schema has no indicator tables and must remain readable.
        with duckdb.connect(str(path)) as con:
            con.execute("UPDATE run_metadata SET schema_version=1")
            for name in ("indicator_values","indicator_fields","indicator_bars"):
                con.execute("DROP TABLE " + name)
        assert read_indicators(path,"one") is None
        assert restore_result(path,"one").indicator_data is None
        assert len(read_database(path)[0]) == 3
    print("DuckDB v1/v2 and numerical pickle roundtrip PASS")
