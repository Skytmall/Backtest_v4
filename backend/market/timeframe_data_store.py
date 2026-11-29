
"""
Multi-Timeframe Data Store

管理單一股票、單一來源時間尺度的固定資料快照，
並在不同資訊時間下進行增量 OHLCV 聚合。

不負責：
    1. 交易日曆生成。
    2. K 線完整性診斷。
    3. 策略及交易執行。
    4. 回測時間推進。
    5. 查詢結果的 LRU 快取。

注意：
    本模組只返回已可見來源資料構成的聚合結果。
    聚合結果不代表目標 K 線已完成。
    completed / partial / incomplete / unknown
    仍由 KLineCompletenessManager 判定。
"""

from __future__ import annotations

from threading import RLock

import numpy as np
import pandas as pd

from backend.market.calendar_index import CalendarIndex
from backend.market.kline_aggregator import KLineAggregator
from backend.market.kline_completeness_manager import (
    KLineCompletenessManager,
)
from backend.market.timeframe_interface import (
    can_aggregate,
    parse_timeframe,
)


VERSION = "1.0.1"


class _TargetState:
    """單一目標時間尺度的動態聚合狀態。"""

    def __init__(self, starts, ends):

        self.starts = tuple(starts)
        self.ends = tuple(ends)

        self.as_of = None
        self.cursor = 0
        self.bars = {}


class MultiTimeframeDataStore:
    """單一來源快照的增量 K 線資料儲存。"""

    def __init__(
        self,
        data: pd.DataFrame,
        calendar: dict | CalendarIndex,
        source_interval: str | None = None,
    ):

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Data must be a DataFrame.")

        self._index = (
            calendar
            if isinstance(calendar, CalendarIndex)
            else CalendarIndex(calendar)
        )

        self._manager = KLineCompletenessManager(
            self._index
        )

        self._aggregator = KLineAggregator(
            self._index.timezone,
            self._index,
        )

        self._lock = RLock()
        self._targets = {}

        source_interval = (
            parse_timeframe(source_interval).code
            if source_interval is not None
            else None
        )

        frame = data.copy(deep=True)

        # 與既有 MarketEnvironment 的日 K
        # 空白欄位處理保持一致。
        if (
            not frame.empty
            and "interval" in frame.columns
            and frame["interval"].eq("1d").all()
        ):
            if (
                "status" in frame
                and frame["status"].isna().all()
            ):
                frame = frame.drop(columns="status")

            boundaries = (
                "period_start",
                "period_end",
            )

            if all(
                col not in frame
                or frame[col].isna().all()
                for col in boundaries
            ):
                frame = frame.drop(
                    columns=list(boundaries),
                    errors="ignore",
                )

        # 固定資料驗證不得依照 as_of 過濾資料。
        if "available_at" not in frame.columns:
            raise ValueError("Missing column: available_at.")

        if source_interval is None:
            if "interval" not in frame.columns:
                raise ValueError("Missing source interval.")

            codes = frame["interval"].dropna().unique()

            if len(codes) != 1:
                raise ValueError(
                    "Explicit source_interval is required."
                )

            source_interval = parse_timeframe(codes[0]).code

        self._source_code = source_interval

        source = self._aggregator._prepare(
            frame,
            self._source_code,
        ).reset_index(drop=True)

        for value in source["available_at"].dropna():
            timestamp = pd.Timestamp(value)

            if timestamp.tzinfo is None:
                raise ValueError(
                    "Timezone-aware availability required."
                )

        source["available_at"] = pd.to_datetime(
            source["available_at"],
            utc=True,
            errors="raise",
        )

        # 保留完整來源快照，包含未知發布時間。
        self._source = source.copy(deep=True)

        blocked_value = np.iinfo(np.int64).max

        self._ready_at = np.full(
            len(source),
            blocked_value,
            dtype=np.int64,
        )

        if not source.empty:
            source_tf = parse_timeframe(self._source_code)

            # 原始來源窗口驗證；不得利用未來價格。
            alignment_input = source.drop(
                columns=["status"],
                errors="ignore",
            )

            starts, ends = (
                self._aggregator._align_source_periods(
                    alignment_input,
                    source_tf,
                    source_tf,
                )
            )

            seen_windows = set()

            for pos, (start, end) in enumerate(
                zip(starts, ends)
            ):
                key = (start, end)

                if key in seen_windows:
                    raise ValueError(
                        "Duplicate source windows."
                    )

                seen_windows.add(key)

                # 不完整來源 K 線不可進入聚合。
                if (
                    "status" in source.columns
                    and source["status"].iloc[pos]
                    != "completed"
                ):
                    continue

                available = source["available_at"].iloc[pos]

                # 未知發布時間保留於快照，
                # 但不設定可見時間。
                if pd.isna(available):
                    continue

                expected, unknown, _ = (
                    self._manager._windows(
                        start,
                        end,
                        source_tf,
                    )
                )

                # 日曆覆蓋未知，不可推定來源完整。
                if unknown or not expected:
                    continue

                if key not in expected:
                    raise ValueError(
                        "Source window does not match calendar."
                    )

                period_close = expected[key]

                if available < period_close:
                    raise ValueError(
                        "Source available before period close."
                    )

                timestamp = source["timestamp"].iloc[pos]

                self._ready_at[pos] = max(
                    timestamp.value,
                    available.value,
                    period_close.value,
                )

        self._ready_at.setflags(write=False)

        # 按資訊可取得時間排序，
        # 不是按原始行情時間排序。
        self._arrival_order = np.argsort(
            self._ready_at,
            kind="stable",
        )

        self._arrival_order.setflags(
            write=False
        )

        self._statistics = {
            "source_preparations": 1,
            "timeframe_builds": 0,
            "incremental_updates": 0,
            "state_rebuilds": 0,
            "history_queries": 0,
        }

    @property
    def source_interval(self):
        return self._source_code

    @property
    def instrument_id(self):

        if self._source.empty:
            return None

        return self._source[
            "instrument_id"
        ].iloc[0]

    def _normalize_as_of(self, as_of):

        timestamp = pd.Timestamp(as_of)

        if (
            pd.isna(timestamp)
            or timestamp.tzinfo is None
        ):
            raise ValueError(
                "Timezone-aware as_of required."
            )

        return timestamp.tz_convert("UTC")

    def _get_target(self, interval):

        code = parse_timeframe(interval).code

        if not can_aggregate(
            self._source_code,
            code,
        ):
            raise ValueError(
                "Incompatible source and target intervals."
            )

        target = self._targets.get(code)

        if target is not None:
            return target

        if self._source.empty:
            starts, ends = (), ()

        else:
            # 沿用既有 Aggregator 的來源驗證、
            # 交易日映射與目標窗口定義。
            # 此工作對每個目標尺度只執行一次。
            validated = self._aggregator._prepare(
                self._source.drop(
                    columns=["status"],
                    errors="ignore",
                ),
                self._source_code,
            ).reset_index(drop=True)

            source = parse_timeframe(
                self._source_code
            )

            destination = parse_timeframe(
                code
            )

            starts, ends = (
                self._aggregator._align_source_periods(
                    validated,
                    source,
                    destination,
                )
            )

            starts = tuple(starts)
            ends = tuple(ends)

        target = _TargetState(
            starts,
            ends,
        )

        self._targets[code] = target

        self._statistics[
            "timeframe_builds"
        ] += 1

        return target

    @staticmethod
    def _add_bar(target, position, source):

        key = (
            target.starts[position],
            target.ends[position],
        )

        row = source.iloc[position]

        current = target.bars.get(key)

        if current is None:

            target.bars[key] = {
                "first": position,
                "last": position,
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row["volume"],
                "available_at": row["available_at"],
                "source_count": 1,
            }

            return

        current["source_count"] += 1

        current["high"] = max(
            current["high"],
            row["high"],
        )

        current["low"] = min(
            current["low"],
            row["low"],
        )

        current["volume"] += row["volume"]

        current["available_at"] = max(
            current["available_at"],
            row["available_at"],
        )

        # 來源資料已依行情 timestamp 排序。
        # 因此不能根據資訊抵達順序決定
        # 聚合 K 線的 open 與 close。
        if position < current["first"]:

            current["first"] = position
            current["open"] = row["open"]

        if position > current["last"]:

            current["last"] = position
            current["close"] = row["close"]

    def _advance(self, target, as_of):

        # 支援時間倒退及任意歷史時間查詢。
        # 倒退時重建動態狀態，固定索引保留。
        if (
            target.as_of is not None
            and as_of < target.as_of
        ):

            target.cursor = 0
            target.bars.clear()

            self._statistics[
                "state_rebuilds"
            ] += 1

        timestamp_ns = as_of.value

        while target.cursor < len(
            self._arrival_order
        ):

            position = int(
                self._arrival_order[target.cursor]
            )

            if self._ready_at[position] > timestamp_ns:
                break

            self._add_bar(
                target,
                position,
                self._source,
            )

            target.cursor += 1

            self._statistics[
                "incremental_updates"
            ] += 1

        target.as_of = as_of

    def get_visible_source(self, as_of):
        """取得目前時間已可見的來源行情副本。"""

        as_of = self._normalize_as_of(as_of)

        with self._lock:

            positions = np.flatnonzero(
                self._ready_at <= as_of.value
            )

            return self._source.iloc[
                positions
            ].copy(deep=True)

    def get_aggregated(
        self,
        interval: str,
        as_of,
        count: int | None = None,
    ) -> pd.DataFrame:
        """
        返回已可見來源資料的增量聚合結果。

        不執行目標 K 線完整性判斷。
        不得將此結果直接視為 completed。
        """

        if (
            count is not None
            and (
                type(count) is not int
                or count <= 0
            )
        ):
            raise ValueError(
                "Count must be positive or None."
            )

        as_of = self._normalize_as_of(
            as_of
        )

        code = parse_timeframe(
            interval
        ).code

        with self._lock:

            target = self._get_target(code)

            self._advance(
                target,
                as_of,
            )

            columns = [
                "instrument_id",
                "timestamp",
                "interval",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "period_start",
                "period_end",
                "available_at",
                "source_count",
            ]

            metadata_columns = [
                key
                for key in (
                    "price_basis",
                    "volume_unit",
                )
                if key in self._source.columns
            ]

            columns += metadata_columns

            items = sorted(
                target.bars.items(),
                key=lambda item: item[0],
            )

            if count is not None:
                items = items[-count:]

            rows = []

            for (start, end), state in items:

                record = {
                    "instrument_id": self.instrument_id,
                    "timestamp": self._source[
                        "timestamp"
                    ].iloc[state["last"]],
                    "interval": code,
                    "open": state["open"],
                    "high": state["high"],
                    "low": state["low"],
                    "close": state["close"],
                    "volume": state["volume"],
                    "period_start": start,
                    "period_end": end,
                    "available_at": state["available_at"],
                    "source_count": state["source_count"],
                }

                for key in metadata_columns:
                    record[key] = self._source[
                        key
                    ].iloc[0]

                rows.append(record)

            self._statistics[
                "history_queries"
            ] += 1

            return pd.DataFrame(
                rows,
                columns=columns,
            )

    def reset(self):
        """重置所有動態時間狀態。"""

        with self._lock:

            for target in self._targets.values():

                target.cursor = 0
                target.as_of = None
                target.bars.clear()

    def get_statistics(self):

        with self._lock:

            return {
                **self._statistics,
                "source_rows": len(self._source),
                "source_interval": self._source_code,
                "timeframes": tuple(
                    self._targets
                ),
            }


def get_timeframe_data_store_info():
    """
    取得 Data Store 模組資訊。

    @debug
    """

    return {
        "module": "timeframe_data_store",
        "version": VERSION,
        "features": [
            "immutable_source_snapshot",
            "source_visibility_filter",
            "lazy_timeframe_mapping",
            "incremental_ohlcv",
            "out_of_order_publication",
            "historical_time_rewind",
            "independent_query_results",
            "runtime_statistics",
        ],
        "limitations": [
            "不負責完整性診斷",
            "不支援原地來源資料修訂",
            "尚未整合 MarketEnvironment",
        ],
    }
