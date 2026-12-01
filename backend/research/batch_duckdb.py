"""Portable per-run DuckDB storage. No pickle and no rerun on read."""
from dataclasses import asdict
from decimal import Decimal
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backend.backtest.indicator_snapshot import TIME_KEYS, freeze_snapshot
from backend.backtest.backtest_runner import BacktestSummary, BacktestResult, RejectedOrder
from backend.backtest.execution_portfolio import MarketOrder, TradeFill
from backend.backtest.numerical.numerical_full_result import NumericalFullResult
from backend.strategies.strategy_contract import SignalAction

ARRAYS = {
    'order_meta': ('BIGINT', 3), 'order_quantities': ('DOUBLE', 1),
    'fill_meta': ('BIGINT', 3), 'fill_values': ('DOUBLE', 4),
    'rejection_meta': ('BIGINT', 3), 'pending_order_ids': ('BIGINT', 1),
    'equity_times': ('BIGINT', 1), 'equity_values': ('DOUBLE', 2),
}


def _json(value):
    return json.dumps(value, ensure_ascii=False, default=str, allow_nan=False)


def _connect(path, read_only=False):
    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError('缺少 DuckDB，請在專案虛擬環境安裝 duckdb。') from exc
    return duckdb.connect(str(path), read_only=read_only)


def _insert(con, name, frame):
    if frame.empty:
        return
    con.register('_batch_frame', frame)
    try:
        con.execute(f'INSERT INTO {name} SELECT * FROM _batch_frame')
    finally:
        con.unregister('_batch_frame')


def _summary_payload(summary):
    return {**asdict(summary), 'final_cash': str(summary.final_cash),
            'final_positions': {k: str(v) for k, v in summary.final_positions.items()}}


def _read_summary(payload):
    payload['final_cash'] = Decimal(payload['final_cash'])
    payload['final_positions'] = {k: Decimal(v) for k, v in payload['final_positions'].items()}
    # Streaming Legacy metrics may have Decimal values stored as strings.
    for key, value in payload['performance'].items():
        if isinstance(value, str):
            try:
                payload['performance'][key] = Decimal(value)
            except Exception:
                pass
    return BacktestSummary(**payload)


def write_database(path, csv_path, metadata, records, metrics, market_frames=None):
    """Write within the caller's staging directory, one database per run.

    Native arrays are inserted in vectorized chunks, not materialized into orders/fills.
    """
    path = Path(path)
    con = _connect(path)
    try:
        con.execute('CREATE TABLE run_metadata (schema_version INTEGER, payload VARCHAR)')
        con.execute('INSERT INTO run_metadata VALUES (2, ?)', [_json(metadata)])
        frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        for key in metrics:
            frame[key] = pd.to_numeric(frame[key], errors='coerce')
        con.register('_results', frame)
        con.execute('CREATE TABLE results AS SELECT * FROM _results')
        con.unregister('_results')
        con.execute('CREATE TABLE result_objects (task_id VARCHAR, kind VARCHAR, payload VARCHAR)')
        for name, (sql_type, width) in ARRAYS.items():
            cols = ', '.join(f'v{i} {sql_type}' for i in range(width))
            con.execute(f'CREATE TABLE detail_{name} (task_id VARCHAR, row_no BIGINT, {cols})')
        buffers = {name: [] for name in ARRAYS}
        objects = []
        con.execute('CREATE TABLE indicator_bars (task_id VARCHAR, row_no BIGINT, timestamp_ns BIGINT, available_at_ns BIGINT)')
        con.execute('CREATE TABLE indicator_fields (task_id VARCHAR, field_no INTEGER, name VARCHAR)')
        con.execute('CREATE TABLE indicator_values (task_id VARCHAR, field_no INTEGER, row_no BIGINT, value DOUBLE)')
        indicator_buffers = {name: [] for name in ('indicator_bars', 'indicator_fields', 'indicator_values')}

        def flush():
            if objects:
                _insert(con, 'result_objects', pd.DataFrame(objects, columns=['task_id', 'kind', 'payload']))
                objects.clear()
            for name, parts in buffers.items():
                if parts:
                    _insert(con, 'detail_' + name, pd.concat(parts, ignore_index=True))
                    parts.clear()
            for name, parts in indicator_buffers.items():
                if parts:
                    _insert(con, name, pd.concat(parts, ignore_index=True))
                    parts.clear()

        for record in records:
            if not record.success:
                continue
            task_id = str(record.task_id)
            result = record.result
            data = getattr(result, 'indicator_data', None)
            if data and not isinstance(result, BacktestSummary):
                row_no = np.arange(len(data['timestamp_ns']), dtype=np.int64)
                indicator_buffers['indicator_bars'].append(pd.DataFrame({
                    'task_id': task_id, 'row_no': row_no,
                    'timestamp_ns': data['timestamp_ns'], 'available_at_ns': data['available_at_ns']}))
                names = [name for name in data if name not in TIME_KEYS]
                indicator_buffers['indicator_fields'].append(pd.DataFrame({
                    'task_id': task_id, 'field_no': np.arange(len(names), dtype=np.int32), 'name': names}))
                for field_no, name in enumerate(names):
                    indicator_buffers['indicator_values'].append(pd.DataFrame({
                        'task_id': task_id, 'field_no': np.int32(field_no), 'row_no': row_no, 'value': data[name]}))
            if isinstance(result, NumericalFullResult):
                payload = dict(summary=_summary_payload(result.to_summary()),
                               instrument_id=result.instrument_id, terminal_open_at=int(result.terminal_open_at))
                objects.append((task_id, 'numerical_full', _json(payload)))
                for name, (_, width) in ARRAYS.items():
                    values = result.get_detail(name).reshape(-1, width)
                    if len(values):
                        part = pd.DataFrame(values, columns=[f'v{i}' for i in range(width)])
                        part.insert(0, 'row_no', np.arange(len(values), dtype=np.int64))
                        part.insert(0, 'task_id', task_id)
                        buffers[name].append(part)
            elif isinstance(result, BacktestSummary):
                objects.append((task_id, 'summary', _json(_summary_payload(result))))
            elif isinstance(result, BacktestResult):
                # Legacy dataclasses: retain exact Decimal strings and timestamps.
                payload = {name: [asdict(x) for x in getattr(result, name)]
                           for name in ('orders', 'fills', 'rejections', 'pending_orders')}
                payload.update(final_cash=result.final_cash, final_positions=result.final_positions,
                               equity_curve=result.equity_curve.to_dict(orient='records'))
                objects.append((task_id, 'legacy_full', _json(payload)))
            else:
                raise TypeError(f'Unsupported result: {type(result).__name__}')
            if len(objects) >= 32:
                flush()
        flush()
        con.execute('CREATE TABLE market_index (instrument VARCHAR, table_name VARCHAR)')
        for i, (instrument, market) in enumerate((market_frames or {}).items()):
            if not isinstance(market, pd.DataFrame):
                continue
            name = f'market_{i}'
            market = market.reset_index() if not isinstance(market.index, pd.RangeIndex) else market
            # Keep exact Decimal data instead of coercing through binary floats.
            market = market.copy()
            for col in market.select_dtypes(include=['object']).columns:
                market[col] = market[col].map(lambda v: None if pd.isna(v) else str(v))
            con.register('_market', market)
            con.execute(f'CREATE TABLE {name} AS SELECT * FROM _market')
            con.unregister('_market')
            con.execute('INSERT INTO market_index VALUES (?, ?)', [str(instrument), name])
        con.execute('CHECKPOINT')
    finally:
        con.close()


def read_metadata(path):
    """Read only metadata, without materializing the result table."""
    con = _connect(path, read_only=True)
    try:
        version, payload = con.execute("SELECT schema_version, payload FROM run_metadata").fetchone()
        if version not in (1, 2): raise ValueError("Unsupported DuckDB result schema")
        return json.loads(payload)
    finally: con.close()


def read_database(path):
    con = _connect(path, read_only=True)
    try:
        version, payload = con.execute('SELECT schema_version, payload FROM run_metadata').fetchone()
        if version not in (1, 2):
            raise ValueError('Unsupported DuckDB result schema')
        return con.execute('SELECT * FROM results').fetchdf(), json.loads(payload)
    finally:
        con.close()


def _read_indicators(con, task_id):
    version = con.execute('SELECT schema_version FROM run_metadata').fetchone()[0]
    if version == 1:
        return None
    if version != 2:
        raise ValueError('Unsupported DuckDB result schema')
    bars = con.execute('SELECT row_no, timestamp_ns, available_at_ns FROM indicator_bars WHERE task_id = ? ORDER BY row_no', [str(task_id)]).fetchdf()
    if bars.empty:
        return None
    rows = np.arange(len(bars), dtype=np.int64)
    if not np.array_equal(bars['row_no'].to_numpy(), rows):
        raise ValueError('Indicator bar alignment mismatch')
    data = {name: bars[name].to_numpy(dtype=np.int64) for name in TIME_KEYS}
    fields = con.execute('SELECT field_no, name FROM indicator_fields WHERE task_id = ? ORDER BY field_no', [str(task_id)]).fetchall()
    if not fields:
        raise ValueError('Missing indicator fields')
    values = con.execute('SELECT field_no, row_no, value FROM indicator_values WHERE task_id = ? ORDER BY field_no, row_no', [str(task_id)]).fetchdf()
    if len(values) != len(rows) * len(fields):
        raise ValueError('Indicator value count mismatch')
    for field_no, name in fields:
        field = values[values['field_no'] == field_no]
        if name in data or not np.array_equal(field['row_no'].to_numpy(), rows):
            raise ValueError('Indicator field alignment mismatch')
        data[name] = field['value'].to_numpy(dtype=np.float64, na_value=np.nan)
    return freeze_snapshot(data)


def read_indicators(path, task_id):
    """Load only the requested task, without market downloads or signal recalculation."""
    con = _connect(path, read_only=True)
    try:
        return _read_indicators(con, task_id)
    finally:
        con.close()


def restore_result(path, task_id):
    """Restore a single result lazily; missing/failed tasks are not fabricated."""
    con = _connect(path, read_only=True)
    try:
        row = con.execute('SELECT kind, payload FROM result_objects WHERE task_id = ?', [str(task_id)]).fetchone()
        if row is None:
            raise KeyError(task_id)
        kind, payload = row[0], json.loads(row[1])
        if kind == 'summary':
            return _read_summary(payload)
        indicator_data = _read_indicators(con, task_id)
        if kind == 'numerical_full':
            summary = _read_summary(payload['summary'])
            details = {}
            for name, (sql_type, width) in ARRAYS.items():
                cols = ', '.join(f'v{i}' for i in range(width))
                values = con.execute(f'SELECT {cols} FROM detail_{name} WHERE task_id = ? ORDER BY row_no', [str(task_id)]).fetchnumpy()
                dtype = np.int64 if sql_type == 'BIGINT' else np.float64
                array = np.column_stack([values[f'v{i}'] for i in range(width)]).astype(dtype, copy=False)
                details[name] = array[:, 0] if width == 1 else array
            return NumericalFullResult(instrument_id=payload['instrument_id'], terminal_open_at=payload['terminal_open_at'],
                                       summary=summary, details=details, indicator_data=indicator_data)
        if kind == 'legacy_full':
            def order(x):
                return MarketOrder(**{**x, 'action': SignalAction(x['action'].split('.')[-1].lower()),
                                      'placed_at': pd.Timestamp(x['placed_at']).to_pydatetime()})
            def fill(x):
                return TradeFill(**{**x, 'action': SignalAction(x['action'].split('.')[-1].lower()),
                                     'filled_at': pd.Timestamp(x['filled_at']).to_pydatetime()})
            equity = pd.DataFrame(payload['equity_curve'])
            equity['as_of'] = pd.to_datetime(equity['as_of'], utc=True)
            for key in ('cash', 'equity'):
                if key in equity:
                    equity[key] = equity[key].map(lambda x: Decimal(str(x)))
            return BacktestResult(orders=tuple(map(order, payload['orders'])), fills=tuple(map(fill, payload['fills'])),
                                  rejections=tuple(RejectedOrder(order(x['order']), x['reason']) for x in payload['rejections']),
                                  pending_orders=tuple(map(order, payload['pending_orders'])), equity_curve=equity,
                                  final_cash=Decimal(payload['final_cash']),
                                  final_positions={k: Decimal(v) for k, v in payload['final_positions'].items()},
                                  indicator_data=indicator_data)
        raise ValueError(f'Unsupported result kind: {kind}')
    finally:
        con.close()


def read_holding_returns(path):
    """Use stored individual holding NAV only; no downloads or benchmark rerun."""
    con = _connect(path, read_only=True)
    try:
        mapping = con.execute("SELECT instrument, table_name FROM market_index WHERE starts_with(instrument, '__hold__:')").fetchall()
        out = {}
        for instrument, name in mapping:
            if not name.startswith('market_') or not name[7:].isdigit():
                raise ValueError('Invalid market table name')
            row = con.execute(f'SELECT try_cast(close AS DOUBLE), try_cast(initial_cash AS DOUBLE) FROM "{name}" ORDER BY rowid DESC LIMIT 1').fetchone()
            if row and row[0] is not None and row[1] is not None and np.isfinite(row).all() and row[1] > 0:
                out[instrument.removeprefix('__hold__:')] = (row[0] / row[1] - 1) * 100
        return out
    finally:
        con.close()


def read_equity(path, task_id):
    """Read one stored NAV series for exploratory analysis, no full result restoration."""
    con = _connect(path, read_only=True)
    try:
        row = con.execute('SELECT kind FROM result_objects WHERE task_id = ?', [str(task_id)]).fetchone()
        if not row or row[0] == 'summary':
            raise ValueError('此任務沒有 FULL 資產資料')
        if row[0] == 'numerical_full':
            frame = con.execute('SELECT t.v0 AS timestamp_ns, v.v1 AS equity FROM detail_equity_times t JOIN detail_equity_values v ON t.task_id = v.task_id AND t.row_no = v.row_no WHERE t.task_id = ? ORDER BY t.row_no', [str(task_id)]).fetchdf()
            return pd.DataFrame({'as_of': pd.to_datetime(frame['timestamp_ns'], unit='ns', utc=True), 'equity': frame['equity']})
        if row[0] == 'legacy_full':
            payload = con.execute('SELECT payload FROM result_objects WHERE task_id = ?', [str(task_id)]).fetchone()[0]
            frame = pd.DataFrame(json.loads(payload)['equity_curve'])
            if frame.empty:
                return pd.DataFrame(columns=['as_of', 'equity'])
            return frame[['as_of', 'equity']]
        raise ValueError('不支援的結果類型')
    finally:
        con.close()


def read_market(path, instrument):
    """Read the shared saved market frame for a selected task only."""
    con = _connect(path, read_only=True)
    try:
        row = con.execute('SELECT table_name FROM market_index WHERE instrument = ?', [str(instrument)]).fetchone()
        if row is None:
            return None
        name = row[0]
        if not name.startswith('market_') or not name[7:].isdigit():
            raise ValueError('Invalid market table name')
        frame = con.execute('SELECT * FROM "' + name + '" ORDER BY rowid').fetchdf()
        for col in ('open_at', 'timestamp', 'available_at'):
            if col in frame:
                frame[col] = pd.to_datetime(frame[col], utc=True)
        for col in ('open', 'high', 'low', 'close', 'volume'):
            if col in frame:
                frame[col] = pd.to_numeric(frame[col], errors='coerce')
        return frame
    finally:
        con.close()
