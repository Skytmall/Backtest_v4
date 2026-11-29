"""Synchronize independently diagnosed timeframes at one information time."""
from __future__ import annotations

import pandas as pd
from backend.market.kline_completeness_manager import KLineCompletenessManager
from backend.market.timeframe_interface import parse_timeframe

VERSION = "1.1.0"


class MultiTimeframeSynchronizer:
    def __init__(self, calendar: dict):
        self._manager = KLineCompletenessManager(calendar)

    @staticmethod
    def _validate_count(count):
        if count is not None and (type(count) is not int or count <= 0):
            raise ValueError("Count must be a positive integer or None.")

    @staticmethod
    def _select_source(data, source_interval):
        if isinstance(data, dict):
            if source_interval is None:
                if len(data) != 1:
                    raise ValueError("Select a source_interval explicitly for multiple sources.")
                source_interval = next(iter(data))
            code = parse_timeframe(source_interval).code
            if code not in data:
                raise ValueError("Selected source is not available.")
            return data[code], code
        if not isinstance(data, pd.DataFrame):
            raise TypeError("Input must be a DataFrame or a source mapping.")
        if source_interval is None:
            if "interval" not in data.columns:
                raise ValueError("Missing source interval.")
            codes = data["interval"].dropna().unique()
            if len(codes) != 1:
                raise ValueError("Select a source_interval explicitly.")
            source_interval = codes[0]
        return data, parse_timeframe(source_interval).code

    def _history(self, prepared, interval, count, completed_only):
        self._validate_count(count)
        result = self._manager.get_bars(prepared["data"], interval, prepared["as_of"],
                                        completed_only, prepared["source"].code,
                                        _prepared=prepared)
        diagnostics = result.attrs["timeframe_diagnostics"]
        if not result.empty:
            result = result.sort_values("period_start")
        if count is not None:
            result = result.tail(count)
        result = result.reset_index(drop=True)
        result.attrs["timeframe_diagnostics"] = diagnostics
        return result

    def get_history(self, data, interval, as_of, count=None, completed_only=True,
                    source_interval=None, include_diagnostics=False):
        if type(include_diagnostics) is not bool:
            raise TypeError("include_diagnostics must be a boolean.")
        data, source = self._select_source(data, source_interval)
        prepared = self._manager.prepare(data, as_of, source)
        result = self._history(prepared, parse_timeframe(interval).code, count, completed_only)
        if include_diagnostics:
            return {"bars": result, "diagnostics": result.attrs["timeframe_diagnostics"]}
        return result

    def synchronize(self, data, intervals, as_of, counts=None, completed_only=True,
                    source_interval=None):
        if not isinstance(intervals, list):
            raise TypeError("Intervals must be a list.")
        if not intervals:
            raise ValueError("Intervals cannot be empty.")
        codes = [parse_timeframe(interval).code for interval in intervals]
        if len(set(codes)) != len(codes):
            raise ValueError("Duplicate timeframes.")
        if counts is None:
            counts = {}
        if not isinstance(counts, dict):
            raise TypeError("Counts must be a dictionary.")
        if set(counts) - set(codes):
            raise ValueError("Unknown timeframe in counts.")
        for count in counts.values():
            self._validate_count(count)
        data, source = self._select_source(data, source_interval)
        prepared = self._manager.prepare(data, as_of, source)
        histories, statistics, diagnostics = {}, {}, {}
        for code in codes:
            history = self._history(prepared, code, counts.get(code), completed_only)
            histories[code] = history
            diagnostics[code] = history.attrs["timeframe_diagnostics"]
            statistics[code] = {"bar_count": len(history),
                                "latest_timestamp": history["timestamp"].iloc[-1] if not history.empty else None,
                                "latest_status": history["status"].iloc[-1] if not history.empty else None}
        return {"status": "completed", "instrument_id": data["instrument_id"].iloc[0] if not data.empty else None,
                "as_of": prepared["as_of"], "intervals": codes, "source_interval": source,
                "completed_only": completed_only, "histories": histories,
                "statistics": statistics, "diagnostics": diagnostics}


def get_timeframe_synchronizer_info():
    """取得時間尺度同步器的版本與支援功能。

    @debug
    """
    return {"module": "timeframe_synchronizer", "version": VERSION, "multi_timeframe": True,
            "shared_time_reference": True, "shared_preprocessing": True,
            "independent_history_count": True, "source_selection": True,
            "completed_only_default": True, "cache": False}
