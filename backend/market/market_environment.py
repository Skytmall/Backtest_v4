"""
Market Environment

整合歷史市場模擬所需的時間、資訊及市場狀態。

不負責：
    1. 資料下載及資料庫操作。
    2. 分析因子計算。
    3. 交易策略判斷。
    4. 持倉及資金管理。
    5. 交易執行。
"""

from __future__ import annotations

import hashlib
import pickle
from copy import deepcopy
from typing import Any

import pandas as pd

from backend.market.time_engine import (
    TimeEngine,
    build_timeline,
)

from backend.market.market_state import MarketState

from backend.market.historical_window import HistoricalWindow
from backend.market.information_guard import InformationGuard
from backend.market.timeframe_synchronizer import MultiTimeframeSynchronizer
from backend.market.timeframe_cache import MultiTimeframeCache
from backend.market.timeframe_interface import parse_timeframe
from backend.market.kline_aggregator import VERSION as AGGREGATOR_VERSION
from backend.market.session_alignment import VERSION as ALIGNMENT_VERSION
from backend.market.session_alignment import SessionAlignment

from backend.market.availability_model import (
    assign_daily_availability,
)


ENVIRONMENT_VERSION = "1.2.0"

AVAILABILITY_MODES = (
    "strict",
    "estimated",
)


def _validate_strict_availability(data: pd.DataFrame) -> None:
    """Reject market data without explicit publication evidence."""

    if data.empty:
        return

    required = (
        "available_at",
        "availability_basis",
        "availability_source",
    )

    missing = [
        name for name in required
        if name not in data.columns
    ]

    if missing:
        raise ValueError(
            f"Strict availability missing columns: {missing}"
        )

    if not data["availability_basis"].eq("provided").all():
        raise ValueError(
            "Strict mode requires provided availability for every bar."
        )

    if data["available_at"].isna().any():
        raise ValueError(
            "Strict mode rejects unknown publication timestamps."
        )

    valid_sources = data["availability_source"].map(
        lambda value: isinstance(value, str)
        and bool(value.strip())
    )

    if not valid_sources.all():
        raise ValueError(
            "Strict mode requires a publication source for every bar."
        )

    for value in data["available_at"]:
        timestamp = pd.Timestamp(value)

        if (
            timestamp.tzinfo is None
            or timestamp.utcoffset() is None
        ):
            raise ValueError(
                "Publication timestamps must include timezone."
            )


def _assign_daily_availability(data, calendars, delay_seconds):
    """Resolve session timestamps before applying the daily close model."""
    frame = data.copy().reset_index(drop=True)
    # Keep the original event time: it is also an information-guard boundary.
    originals = []
    for value in frame["timestamp"]:
        timestamp = pd.Timestamp(value)
        if pd.isna(timestamp) or timestamp.tzinfo is None:
            raise ValueError("Timestamp must include timezone.")
        originals.append(timestamp.tz_convert("UTC"))

    by_market = {calendar["market"]: calendar for calendar in calendars}
    sessions = {}
    surrogate = []
    for instrument, timestamp in zip(frame["instrument_id"], originals):
        if not isinstance(instrument, str) or ":" not in instrument:
            raise ValueError("Invalid instrument ID.")
        market = instrument.split(":", 1)[0]
        if market not in by_market:
            raise ValueError(f"Missing calendar: {market}")
        calendar = by_market[market]
        if market not in sessions:
            sessions[market] = SessionAlignment(calendar).get_sessions()
        market_sessions = sessions[market]
        matches = market_sessions.loc[
            market_sessions["session_start"].le(timestamp)
            & market_sessions["session_end"].ge(timestamp),
            "trading_date",
        ].unique()
        if len(matches) > 1:
            raise ValueError("Ambiguous trading date at session boundary.")
        local = timestamp.tz_convert(calendar["timezone"])
        day = matches[0] if len(matches) else local.strftime("%Y-%m-%d")
        # Noon is only a lookup label for the existing model, never an event.
        surrogate.append(pd.Timestamp(day).tz_localize(calendar["timezone"]) + pd.Timedelta(hours=12))

    frame["timestamp"] = pd.to_datetime(surrogate, utc=True)
    result = assign_daily_availability(frame, calendars, delay_seconds)
    result["timestamp"] = pd.to_datetime(originals, utc=True)
    return result


class MarketEnvironment:
    """管理獨立的歷史市場模擬環境。"""

    def __init__(
        self,
        data: pd.DataFrame,
        calendars: list[dict],
        start: str,
        end: str,
        time_mode: str = "daily_close",
        availability_mode: str = "strict",
        delay_seconds: int = 0,
        source_interval: str | None = None,
        cache: MultiTimeframeCache | None = None,
    ) -> None:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Data must be a DataFrame.")

        if availability_mode not in AVAILABILITY_MODES:
            raise ValueError(
                f"Unsupported availability mode: "
                f"{availability_mode}"
            )

        timeline = build_timeline(
            calendars=calendars,
            start=start,
            end=end,
            mode=time_mode,
        )

        if not timeline:
            raise ValueError("Empty simulation timeline.")

        if cache is not None and not isinstance(cache, MultiTimeframeCache):
            raise TypeError("Invalid timeframe cache.")

        if "interval" not in data.columns:
            raise ValueError("Missing column: interval")

        source_codes = data["interval"].dropna().unique()
        if source_interval is None:
            if len(source_codes) > 1:
                raise ValueError("Select a source interval explicitly.")
            source_interval = source_codes[0] if len(source_codes) else "1d"
        source_interval = parse_timeframe(source_interval).code

        daily_mask = data["interval"].eq("1d")
        daily = _assign_daily_availability(
            data=data.loc[daily_mask],
            calendars=calendars,
            delay_seconds=delay_seconds,
        )
        other = data.loc[~daily_mask].copy()
        if "available_at" not in other.columns:
            other["available_at"] = pd.NaT
        if "availability_basis" not in other.columns:
            other["availability_basis"] = other["available_at"].notna().map(
                {True: "provided", False: "unknown"}
            )
        prepared = pd.concat([daily, other], ignore_index=True)

        # 不允許直接使用具有版本衝突的行情
        if prepared.duplicated(
            subset=[
                "instrument_id",
                "timestamp",
                "interval",
            ]
        ).any():

            raise ValueError(
                "Duplicate market records. "
                "Resolve batch versions before simulation."
            )

        # Strict mode rejects invalid publication evidence.
        # Never silently hide invalid market data.
        if availability_mode == "strict":
            _validate_strict_availability(prepared)

        # Extend the calendar timeline with daily publication events.
        # Only include bars whose closing timestamps are inside
        # the selected calendar simulation window.
        calendar_times = pd.to_datetime(timeline, utc=True)
        first_time = calendar_times.min()
        last_time = calendar_times.max()

        daily_publications = prepared.loc[
            prepared["interval"].eq("1d")
            & prepared["timestamp"].ge(first_time)
            & prepared["timestamp"].le(last_time)
            & prepared["available_at"].notna(),
            "available_at",
        ]

        publication_times = pd.to_datetime(
            daily_publications,
            utc=True,
        )

        timeline = sorted(
            set(timeline)
            | {
                timestamp.isoformat()
                for timestamp in publication_times
            }
        )

        self._time_engine = TimeEngine(timeline)

        # MarketState has no period-end validation; retain its original daily
        # scope rather than exposing unfinished non-daily source bars.
        daily_prepared = prepared.loc[prepared["interval"].eq("1d")]
        self._market_state = MarketState(
            data=daily_prepared,
        )

        self._historical_window = HistoricalWindow(
            data=daily_prepared,
        )

        self._guard = InformationGuard(prepared, event_column="timestamp")
        self._calendars = {
            calendar["market"]: deepcopy(calendar) for calendar in calendars
        }
        self._synchronizers = {
            market: MultiTimeframeSynchronizer(calendar)
            for market, calendar in self._calendars.items()
        }
        self._source_interval = source_interval
        self._cache = cache

        self._start = start
        self._end = end

        self._time_mode = time_mode
        self._availability_mode = availability_mode

        self._delay_seconds = delay_seconds

        self._markets = tuple(sorted(
            calendar["market"]
            for calendar in calendars
        ))

    # ==============================================
    # 時間狀態
    # ==============================================

    @property
    def current_time(self):
        """取得目前模擬時間。"""

        return self._time_engine.current_time

    @property
    def finished(self) -> bool:
        """判定模擬時間是否已到達終點。"""

        return self._time_engine.finished

    @property
    def remaining(self) -> int:
        """取得剩餘模擬步數。"""

        return self._time_engine.remaining

    # ==============================================
    # 模擬時間推進
    # ==============================================

    def step(self):
        """推進一個時間點並更新市場狀態。"""

        next_time = self._time_engine.peek()

        if next_time is None:
            return None

        self._market_state.advance_to(
            next_time
        )

        return self._time_engine.advance()

    def reset(self) -> None:
        """重置模擬環境。"""

        self._time_engine.reset()
        self._market_state.reset()
        if self._cache is not None:
            self._cache.clear()

    # ==============================================
    # 市場資訊查詢
    # ==============================================

    def get_instrument_state(
        self,
        instrument_id: str,
        interval: str = "1d",
    ) -> dict | None:
        """取得指定商品目前已知的市場行情。"""

        return self._market_state.get_instrument_state(
            instrument_id=instrument_id,
            interval=interval,
        )

    def list_instruments(self) -> list[str]:
        """列出目前具有可見行情的商品。"""

        return self._market_state.list_instruments()

    def get_history(
        self,
        instrument_id: str,
        count: int,
        interval: str = "1d",
        completed_only: bool = True,
    ) -> pd.DataFrame:
        """取得目前模擬時間的歷史行情。"""

        if type(count) is not int or count <= 0:
            raise ValueError("Count must be a positive integer.")
        if type(completed_only) is not bool:
            raise TypeError("completed_only must be a boolean.")
        if interval == "1d" and self._source_interval == "1d" and completed_only:
            history = self._historical_window.get_history(
                instrument_id=instrument_id,
                current_time=self.current_time,
                count=count,
                interval=interval,
            )
            if self.current_time is not None and not history.empty:
                checked = self.get_multi_timeframe_history(
                    instrument_id, [interval], None, True
                )["histories"][interval]
                if "timeframe_diagnostics" in checked.attrs:
                    history.attrs["timeframe_diagnostics"] = deepcopy(
                        checked.attrs["timeframe_diagnostics"]
                    )
                    matching = checked.loc[
                        checked["timestamp"].eq(history["timestamp"].iloc[0])
                    ]
                    if not matching.empty:
                        history.attrs["timeframe_history_period_start"] = (
                            matching["period_start"].iloc[0]
                        )
            return history
        return self.get_multi_timeframe_history(
            instrument_id, [interval], {interval: count}, completed_only
        )["histories"][interval]

    def get_multi_timeframe_history(
        self,
        instrument_id: str,
        intervals: list[str],
        counts: dict[str, int] | None = None,
        completed_only: bool = True,
    ) -> dict[str, Any]:
        """查詢目前模擬時間下的多時間尺度行情。"""

        if not isinstance(instrument_id, str) or ":" not in instrument_id:
            raise ValueError("Invalid instrument ID.")
        market = instrument_id.split(":", 1)[0]
        if market not in self._synchronizers:
            raise ValueError(f"Missing calendar: {market}")
        if self.current_time is None:
            empty = self._historical_window.get_history(
                instrument_id, None, 1, self._source_interval
            )
            return {
                "status": "not_started",
                "instrument_id": instrument_id,
                "as_of": None,
                "intervals": list(intervals),
                "completed_only": completed_only,
                "histories": {interval: empty.copy() for interval in intervals},
                "statistics": {},
            }

        visible = self._guard.get_visible_data(self.current_time)
        visible = visible.loc[
            visible["instrument_id"].eq(instrument_id)
            & visible["interval"].eq(self._source_interval)
        ].copy()
        if self._source_interval == "1d":
            # Concatenating intraday rows can introduce entirely empty daily
            # metadata columns. Partial values remain subject to validation.
            if "status" in visible and visible["status"].isna().all():
                visible = visible.drop(columns="status")
            boundaries = ["period_start", "period_end"]
            if all(column not in visible or visible[column].isna().all()
                   for column in boundaries):
                visible = visible.drop(columns=boundaries, errors="ignore")
        synchronizer = self._synchronizers[market]

        # The key includes the whole visible snapshot, calendar and time; a
        # later partial bar can never be reused for an earlier simulation time.
        key = None
        if self._cache is not None:
            try:
                key = hashlib.sha256(pickle.dumps((
                    instrument_id, self._source_interval, intervals, counts,
                    completed_only, self._availability_mode, self.current_time,
                    self._calendars[market], AGGREGATOR_VERSION,
                    ALIGNMENT_VERSION, visible,
                ), protocol=pickle.HIGHEST_PROTOCOL)).hexdigest()
            except (pickle.PicklingError, TypeError, AttributeError, ValueError):
                key = None

        # Cache each DataFrame independently; metadata is reconstructed only
        # by the synchronizer, so a miss falls back to the full safe calculation.
        if key is not None:
            cached = [self._cache.get((key, code)) for code in intervals]
            if all(item is not None for item in cached):
                return {
                    "status": "completed", "instrument_id": instrument_id,
                    "as_of": pd.Timestamp(self.current_time),
                    "intervals": list(intervals), "completed_only": completed_only,
                    "source_interval": self._source_interval,
                    "histories": dict(zip(intervals, cached)),
                    "diagnostics": {
                        code: deepcopy(frame.attrs.get("timeframe_diagnostics"))
                        for code, frame in zip(intervals, cached)
                    },
                    "statistics": {
                        code: {"bar_count": len(frame),
                               "latest_timestamp": frame["timestamp"].iloc[-1] if not frame.empty else None,
                               "latest_status": frame["status"].iloc[-1] if not frame.empty else None}
                        for code, frame in zip(intervals, cached)
                    },
                }
        result = synchronizer.synchronize(
            data=visible, intervals=intervals, as_of=self.current_time,
            counts=counts, completed_only=completed_only,
            source_interval=self._source_interval,
        )
        if key is not None:
            for code, history in result["histories"].items():
                try:
                    self._cache.put((key, code), history)
                except (pickle.PicklingError, TypeError, AttributeError, ValueError):
                    pass
        return result

    def get_market_snapshot(self) -> dict[str, Any]:
        """取得目前市場快照。"""

        return self._market_state.get_snapshot()

    def get_environment_state(self) -> dict[str, Any]:
        """取得模擬環境狀態。"""

        return {
            "start": self._start,
            "end": self._end,

            "markets": list(self._markets),

            "time_mode": self._time_mode,
            "availability_mode": self._availability_mode,
            "delay_seconds": self._delay_seconds,

            "time": self._time_engine.get_state(),

            "visible_instrument_count": len(
                self.list_instruments()
            ),
        }


# ==================================================
# 模組資訊
# ==================================================

def get_environment_info() -> dict[str, Any]:
    """
    取得歷史市場模擬環境資訊。

    @debug
    """

    return {
        "module": "market_environment",
        "version": ENVIRONMENT_VERSION,

        "availability_modes": list(
            AVAILABILITY_MODES
        ),

        "supported_features": [
            "historical_market_simulation",
            "multiple_markets",
            "multiple_instruments",
            "independent_environments",
            "preloaded_market_data",
            "incremental_state_update",
            "point_in_time_access",
            "historical_window_query",
            "multi_timeframe_history",
            "explicit_source_interval",
            "optional_timeframe_cache",
            "market_snapshot",
            "environment_reset",
        ],

        "limitations": [
            "時間推進仍限日收盤或交易時段邊界，非完整盤中回測",
            "不會為延遲發布建立獨立時間事件",
            "增量聚合尚未實作，快取未命中時完整重新聚合",
            "尚未整合公司行為",
            "尚未處理歷史資料版本修正",
            "尚未整合分析因子",
            "尚未整合交易策略",
            "尚未整合資金及持倉管理",
        ],
    }
