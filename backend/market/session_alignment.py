"""
Trading Session Alignment

負責交易時段辨識、盤中時間窗口生成及來源 K 線對齊。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.market.calendar_index import CalendarIndex
from backend.market.timeframe_interface import (
    TimeframeUnit,
    parse_timeframe,
)


VERSION = "1.1.0"


class SessionAlignment:

    def __init__(
        self,
        calendar: dict | CalendarIndex,
    ):

        self._index = (
            calendar
            if isinstance(calendar, CalendarIndex)
            else CalendarIndex(calendar)
        )

        self._timezone = self._index.timezone

        (
            self._starts,
            self._ends,
            self._labels,
        ) = self._index.get_session_arrays()

        self._sessions = self._index.get_session_frame()

    # ==============================================
    # Timestamp handling
    # ==============================================

    @staticmethod
    def _to_utc(value):

        return CalendarIndex.to_utc(value)

    @classmethod
    def _timestamp_array(cls, values):

        return CalendarIndex.timestamp_index(values).asi8

    # ==============================================
    # Trading sessions
    # ==============================================

    def get_sessions(self) -> pd.DataFrame:

        return self._sessions.copy(deep=True)

    # ==============================================
    # Intraday timeframe
    # ==============================================

    @staticmethod
    def _duration(interval: str):

        timeframe = parse_timeframe(interval)

        if not timeframe.is_intraday:
            raise ValueError(
                "Intraday timeframe required."
            )

        minutes = timeframe.multiplier * (
            60 if timeframe.unit == TimeframeUnit.HOUR
            else 1
        )

        return pd.Timedelta(minutes=minutes)

    # ==============================================
    # Session matching
    # ==============================================

    def align(
        self,
        data: pd.DataFrame,
        interval: str,
    ) -> pd.DataFrame:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Input must be a DataFrame.")

        required = {"period_start", "period_end"}

        if not required.issubset(data.columns):
            raise ValueError(
                "Missing source period boundaries."
            )

        duration = self._duration(interval)

        frame = data.copy().reset_index(drop=True)

        if frame.empty:

            frame["trading_date"] = pd.Series(dtype="str")

            for column in (
                "session_start",
                "session_end",
                "target_start",
                "target_end",
            ):

                frame[column] = pd.Series(
                    dtype="datetime64[ns, UTC]"
                )

            return frame

        if self._sessions.empty:
            raise ValueError(
                "No trading sessions available."
            )

        starts = self._timestamp_array(
            frame["period_start"]
        )

        ends = self._timestamp_array(
            frame["period_end"]
        )

        if np.any(ends <= starts):
            raise ValueError(
                "Invalid source period."
            )

        # Find the session containing each source bar.

        indices = np.searchsorted(
            self._starts,
            starts,
            side="right",
        ) - 1

        if np.any(indices < 0):
            raise ValueError(
                "Source bar outside trading sessions."
            )

        session_starts = self._starts[indices]
        session_ends = self._ends[indices]

        if np.any(starts >= session_ends):
            raise ValueError(
                "Source bar outside trading sessions."
            )

        if np.any(ends > session_ends):
            raise ValueError(
                "Source bar crosses session boundary."
            )

        # Calculate target windows.

        width = duration.value

        offsets = starts - session_starts

        target_starts = (
            session_starts
            + (offsets // width) * width
        )

        remaining = session_ends - target_starts

        target_ends = (
            target_starts
            + np.minimum(width, remaining)
        )

        if np.any(ends > target_ends):
            raise ValueError(
                "Source bar crosses target boundary."
            )

        frame["trading_date"] = self._labels[indices]

        frame["session_start"] = pd.to_datetime(
            session_starts,
            unit="ns",
            utc=True,
        )

        frame["session_end"] = pd.to_datetime(
            session_ends,
            unit="ns",
            utc=True,
        )

        frame["target_start"] = pd.to_datetime(
            target_starts,
            unit="ns",
            utc=True,
        )

        frame["target_end"] = pd.to_datetime(
            target_ends,
            unit="ns",
            utc=True,
        )

        return frame


def get_session_alignment_info() -> dict:
    """
    取得交易時段對齊模組資訊。

    @debug
    """

    return {
        "module": "session_alignment",
        "version": VERSION,
        "session_based_alignment": True,
        "overnight_sessions": True,
        "multiple_daily_sessions": True,
        "shortened_sessions": True,
        "vectorized_alignment": True,
        "shared_calendar_index": True,
        "precomputed_session_index": True,
        "ohlcv_aggregation": False,
        "completeness_validation": False,
    }
