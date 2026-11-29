
"""
Calendar Index

負責交易日曆前處理及時間索引。

不負責：
    1. 建立或下載交易日曆。
    2. K 線聚合。
    3. 資料完整性判斷。
    4. 回測時間推進。
"""

from __future__ import annotations

from datetime import date, timedelta
from types import MappingProxyType
from zoneinfo import ZoneInfo
import hashlib
import json

import numpy as np
import pandas as pd


VERSION = "1.0.2"


class CalendarIndex:
    """唯讀交易日曆索引。"""

    def __init__(self, calendar: dict):

        if not isinstance(calendar, dict):
            raise TypeError("Calendar must be a dictionary.")

        self._market = calendar["market"]
        self._timezone = calendar["timezone"]

        self._calendar_version = calendar.get(
            "calendar_version"
        )

        ZoneInfo(self._timezone)

        statuses = {}
        sessions_by_date = {}
        last_closes = {}
        rows = []

        for key, record in calendar["days"].items():

            day = date.fromisoformat(key).isoformat()

            if day in statuses:
                raise ValueError(
                    f"Duplicate calendar date: {day}"
                )

            status = record["status"]

            if status not in ("trading", "closed"):
                raise ValueError(
                    f"Invalid calendar status: {status}"
                )

            statuses[day] = status

            sessions = record["sessions"]

            if status == "closed":

                if sessions:
                    raise ValueError(
                        "Closed day contains trading sessions."
                    )

                sessions_by_date[day] = ()
                continue

            if not sessions:
                raise ValueError(
                    f"Missing trading sessions: {day}"
                )

            parsed = []

            for session in sessions:

                start = self.to_utc(session["open"])
                end = self.to_utc(session["close"])

                if end <= start:
                    raise ValueError(
                        "Invalid trading session."
                    )

                parsed.append((start, end))
                rows.append((day, start, end))

            parsed.sort(key=lambda value: value[0])

            sessions_by_date[day] = tuple(parsed)

            last_closes[day] = max(
                end for _, end in parsed
            )

        rows.sort(key=lambda value: value[1])

        intervals = pd.IntervalIndex.from_arrays(
            pd.DatetimeIndex(
                [row[1] for row in rows],
                tz="UTC",
            ),
            pd.DatetimeIndex(
                [row[2] for row in rows],
                tz="UTC",
            ),
            closed="left",
        )

        if intervals.is_overlapping:
            raise ValueError(
                "Overlapping trading sessions."
            )

        self._statuses = MappingProxyType(statuses)

        self._sessions_by_date = MappingProxyType(
            sessions_by_date
        )

        self._last_closes = MappingProxyType(
            last_closes
        )

        self._dates = tuple(sorted(statuses))

        self._trading_dates = tuple(
            key for key in self._dates
            if statuses[key] == "trading"
        )

        self._closed_dates = tuple(
            key for key in self._dates
            if statuses[key] == "closed"
        )

        self._rows = tuple(rows)

        self._labels = np.asarray(
            [row[0] for row in rows],
            dtype="U10",
        )

        self._starts = np.asarray(
            [row[1].value for row in rows],
            dtype=np.int64,
        )

        self._ends = np.asarray(
            [row[2].value for row in rows],
            dtype=np.int64,
        )

        self._labels.setflags(write=False)
        self._starts.setflags(write=False)
        self._ends.setflags(write=False)

        # 預先判斷當地日期標籤是否與其他
        # 交易日期的跨日時段發生衝突。

        self._ambiguous_dates = frozenset(
            self._build_ambiguous_dates()
        )

        # 日曆內容識別只在初始化時建立。

        payload = json.dumps(
            {
                "market": self._market,
                "timezone": self._timezone,
                "calendar_version": self._calendar_version,
                "days": statuses,
                "sessions": [
                    (day, start.isoformat(), end.isoformat())
                    for day, start, end in rows
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

        self._fingerprint = hashlib.sha256(
            payload
        ).hexdigest()

    # ==============================================
    # Basic information
    # ==============================================

    @property
    def market(self):
        return self._market

    @property
    def timezone(self):
        return self._timezone

    @property
    def calendar_version(self):
        return self._calendar_version

    @property
    def fingerprint(self):
        return self._fingerprint

    @property
    def first_date(self):
        return self._dates[0] if self._dates else None

    @property
    def last_date(self):
        return self._dates[-1] if self._dates else None

    @property
    def dates(self):
        return self._dates

    @property
    def trading_dates(self):
        return self._trading_dates

    @property
    def closed_dates(self):
        return self._closed_dates

    # ==============================================
    # Timestamp handling
    # ==============================================

    @staticmethod
    def to_utc(value):

        timestamp = pd.Timestamp(value)

        if pd.isna(timestamp):
            raise ValueError("Missing timestamp.")

        if timestamp.tzinfo is None:
            raise ValueError(
                "Timezone-aware timestamp required."
            )

        return timestamp.tz_convert("UTC")

    @classmethod
    def timestamp_index(cls, values):

        if isinstance(values, pd.Series):

            if isinstance(
                values.dtype,
                pd.DatetimeTZDtype,
            ):

                result = pd.DatetimeIndex(
                    values
                ).tz_convert("UTC")

                if result.hasnans:
                    raise ValueError(
                        "Missing timestamp."
                    )

                return result.as_unit("ns")

        if isinstance(values, pd.DatetimeIndex):

            if values.tz is None:
                raise ValueError(
                    "Timezone-aware timestamps required."
                )

            if values.hasnans:
                raise ValueError(
                    "Missing timestamp."
                )

            return (
                values
                .tz_convert("UTC")
                .as_unit("ns")
            )

        return pd.DatetimeIndex(
            [cls.to_utc(value) for value in values],
            tz="UTC",
        ).as_unit("ns")

    @staticmethod
    def _date_key(value):

        if (
            isinstance(value, str)
            and len(value) == 10
            and value[4] == "-"
            and value[7] == "-"
        ):
            return date.fromisoformat(value).isoformat()

        timestamp = pd.Timestamp(value)

        if pd.isna(timestamp):
            raise ValueError("Invalid calendar date.")

        if timestamp.tzinfo is not None:
            raise ValueError(
                "Calendar date must be timezone-naive."
            )

        if timestamp != timestamp.normalize():
            raise ValueError(
                "Calendar date must not include time."
            )

        return timestamp.strftime("%Y-%m-%d")

    # ==============================================
    # Calendar lookup
    # ==============================================

    def get_day_status(self, value):

        key = self._date_key(value)

        return self._statuses.get(
            key,
            "unknown",
        )

    def get_sessions(self, value):
        """Unknown: None; closed: empty tuple."""

        key = self._date_key(value)

        return self._sessions_by_date.get(key)

    def get_last_close(self, value):

        key = self._date_key(value)

        return self._last_closes.get(key)

    def query_dates(self, start, end):

        first = self._date_key(start)
        stop = self._date_key(end)

        if stop <= first:
            raise ValueError(
                "Invalid calendar range."
            )

        dates = pd.date_range(
            first,
            stop,
            inclusive="left",
            freq="D",
        ).strftime("%Y-%m-%d")

        statuses = pd.Index(dates).map(self._statuses)

        trading = dates[
            statuses == "trading"
        ].tolist()

        closed = dates[
            statuses == "closed"
        ].tolist()

        unknown = dates[
            statuses.isna()
        ].tolist()

        return {
            "market": self._market,
            "timezone": self._timezone,
            "start": first,
            "end": stop,
            "trading_dates": trading,
            "closed_dates": closed,
            "unknown_dates": unknown,
            "trading_day_count": len(trading),
            "closed_day_count": len(closed),
            "unknown_day_count": len(unknown),
            "fully_known": not unknown,
        }

    # ==============================================
    # Session lookup
    # ==============================================

    def get_session_arrays(self):

        # 回傳副本，避免外部修改原始索引。

        return (
            self._starts.copy(),
            self._ends.copy(),
            self._labels.copy(),
        )

    def get_session_frame(self):

        return pd.DataFrame({
            "trading_date": self._labels.copy(),
            "session_start": pd.to_datetime(
                self._starts.copy(),
                unit="ns",
                utc=True,
            ),
            "session_end": pd.to_datetime(
                self._ends.copy(),
                unit="ns",
                utc=True,
            ),
        })

    def find_session(self, timestamp):

        value = self.to_utc(timestamp).value

        index = int(
            np.searchsorted(
                self._starts,
                value,
                side="right",
            ) - 1
        )

        if index < 0:
            return None

        if value >= self._ends[index]:
            return None

        return self._rows[index]

    def find_window_session(self, start, end):

        start = self.to_utc(start)
        end = self.to_utc(end)

        if end <= start:
            raise ValueError(
                "Invalid source window."
            )

        session = self.find_session(start)

        if session is None:
            raise ValueError(
                "Source window outside trading sessions."
            )

        if end > session[2]:
            raise ValueError(
                "Source window crosses session boundary."
            )

        return session

    # ==============================================
    # Trading date mapping
    # ==============================================

    def _build_ambiguous_dates(self):

        ambiguous = set()

        for label, opening, closing in self._rows:

            first = opening.tz_convert(
                self._timezone
            ).date()

            # 交易時段採左閉右開區間。

            last = (
                closing - pd.Timedelta(nanoseconds=1)
            ).tz_convert(self._timezone).date()

            cursor = first

            while cursor <= last:

                key = cursor.isoformat()

                if key != label:
                    ambiguous.add(key)

                cursor += timedelta(days=1)

        return ambiguous

    def resolve_trading_dates(self, timestamps):
        """
        批次解析日 K 時間標籤。

        優先使用實際交易時段。
        其次使用無歧義的當地交易日標籤。
        """

        values = self.timestamp_index(timestamps)

        if not len(values):
            return pd.DatetimeIndex([])

        if not len(self._starts):
            raise ValueError(
                "No trading sessions available."
            )

        ns = values.asi8

        active = np.searchsorted(
            self._starts,
            ns,
            side="right",
        ) - 1

        safe_active = np.maximum(active, 0)

        active_mask = (
            (active >= 0)
            & (ns < self._ends[safe_active])
        )

        closing = np.searchsorted(
            self._ends,
            ns,
            side="left",
        )

        safe_closing = np.minimum(
            closing,
            len(self._ends) - 1,
        )

        closing_mask = (
            (closing < len(self._ends))
            & (ns == self._ends[safe_closing])
        )

        conflict = (
            active_mask
            & closing_mask
            & (
                self._labels[safe_active]
                != self._labels[safe_closing]
            )
        )

        if conflict.any():
            raise ValueError(
                "Ambiguous trading date at session boundary."
            )

        result = np.empty(
            len(values),
            dtype="U10",
        )

        result[active_mask] = self._labels[
            safe_active[active_mask]
        ]

        closing_only = (
            closing_mask & ~active_mask
        )

        result[closing_only] = self._labels[
            safe_closing[closing_only]
        ]

        unresolved = ~(
            active_mask | closing_mask
        )

        if unresolved.any():

            local_dates = (
                values[unresolved]
                .tz_convert(self._timezone)
                .strftime("%Y-%m-%d")
            )

            for key in set(local_dates):

                if self._statuses.get(key) != "trading":

                    raise ValueError(
                        "Cannot determine trading date "
                        f"from timestamp: {key}"
                    )

                if key in self._ambiguous_dates:

                    raise ValueError(
                        f"Ambiguous local-date label: {key}"
                    )

            result[unresolved] = local_dates

        return pd.DatetimeIndex(
            pd.to_datetime(
                result,
                format="%Y-%m-%d",
                errors="raise",
            )
        ).as_unit("ns")

    def resolve_trading_date(self, timestamp):

        result = self.resolve_trading_dates(
            [timestamp]
        )

        return result[0].strftime("%Y-%m-%d")

    # ==============================================
    # Index information
    # ==============================================

    def get_statistics(self):

        return {
            "market": self._market,
            "timezone": self._timezone,
            "calendar_version": self._calendar_version,
            "fingerprint": self._fingerprint,
            "first_date": self.first_date,
            "last_date": self.last_date,
            "known_dates": len(self._dates),
            "trading_dates": len(self._trading_dates),
            "closed_dates": len(self._closed_dates),
            "sessions": len(self._rows),
            "ambiguous_dates": len(
                self._ambiguous_dates
            ),
            "array_bytes": (
                self._starts.nbytes
                + self._ends.nbytes
                + self._labels.nbytes
            ),
        }


def get_calendar_index_info():
    """
    取得交易日曆索引模組資訊。

    @debug
    """

    return {
        "module": "calendar_index",
        "version": VERSION,
        "supported_features": [
            "precomputed_calendar_index",
            "calendar_fingerprint",
            "utc_session_index",
            "binary_search",
            "vectorized_trading_date_mapping",
            "overnight_sessions",
            "multiple_daily_sessions",
            "unknown_date_detection",
            "ambiguous_date_detection",
            "session_overlap_validation",
        ],
    }
