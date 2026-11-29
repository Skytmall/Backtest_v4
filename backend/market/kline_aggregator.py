"""
K-Line Aggregator

將來源 K 線聚合為較大時間尺度的 OHLCV 資料。

不負責交易日完整性、資訊可見性及快取管理。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.market.calendar_index import CalendarIndex
from backend.market.session_alignment import SessionAlignment
from backend.market.timeframe_interface import (
    TimeframeUnit,
    can_aggregate,
    parse_timeframe,
)


VERSION = "1.4.0"

REQUIRED_COLUMNS = (
    "instrument_id",
    "timestamp",
    "interval",
    "open",
    "high",
    "low",
    "close",
    "volume",
)


class KLineAggregator:

    def __init__(
        self,
        market_timezone: str,
        calendar: dict | CalendarIndex | None = None,
    ):

        self._timezone = market_timezone

        self._calendar_index = (
            calendar
            if isinstance(calendar, CalendarIndex)
            else CalendarIndex(calendar)
            if calendar is not None
            else None
        )

        if (
            self._calendar_index is not None
            and self._calendar_index.timezone
            != market_timezone
        ):
            raise ValueError(
                "Calendar timezone does not match market timezone."
            )

        self._alignment = (
            SessionAlignment(self._calendar_index)
            if self._calendar_index is not None
            else None
        )

    # ==============================================
    # Input validation
    # ==============================================

    def _prepare(
        self,
        data: pd.DataFrame,
        source_interval: str = "1d",
    ) -> pd.DataFrame:

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Input must be a DataFrame.")

        missing = set(REQUIRED_COLUMNS) - set(data.columns)

        if missing:
            raise ValueError(f"Missing columns: {missing}")

        frame = data.copy()

        if frame.empty:
            return frame

        if frame["instrument_id"].isna().any():
            raise ValueError("Missing instrument identity.")

        if frame["instrument_id"].nunique() != 1:
            raise ValueError("Only one instrument is allowed.")

        if not frame["interval"].eq(source_interval).all():
            raise ValueError("Mixed source intervals.")

        for column in ("price_basis", "volume_unit"):

            if column in frame.columns:
                if frame[column].nunique(dropna=False) > 1:
                    raise ValueError(f"Mixed {column} values.")

        timestamps = pd.to_datetime(
            frame["timestamp"],
            errors="raise",
        )

        if timestamps.dt.tz is None:
            raise ValueError("Timezone-aware timestamps required.")

        if timestamps.isna().any():
            raise ValueError("Missing timestamps.")

        frame["timestamp"] = timestamps.dt.tz_convert("UTC")

        frame = frame.sort_values("timestamp")

        frame["_local_date"] = (
            frame["timestamp"]
            .dt.tz_convert(self._timezone)
            .dt.tz_localize(None)
            .dt.normalize()
        )

        if frame["timestamp"].duplicated().any():
            raise ValueError("Duplicate source timestamps.")

        if (
            source_interval == "1d"
            and self._alignment is None
            and not {"period_start", "period_end"}.issubset(frame.columns)
            and frame["_local_date"].duplicated().any()
        ):
            raise ValueError("Duplicate trading dates.")

        for column in ("open", "high", "low", "close", "volume"):

            frame[column] = pd.to_numeric(
                frame[column],
                errors="raise",
            )

            if not np.isfinite(frame[column]).all():
                raise ValueError(f"Invalid values: {column}")

        if (frame["volume"] < 0).any():
            raise ValueError("Negative volume.")

        return frame

    # ==============================================
    # Calendar period alignment
    # ==============================================

    def _daily_trading_dates(self, timestamps):
        """Resolve trading dates using the shared calendar index."""

        if self._calendar_index is None:
            raise ValueError("Calendar is required.")

        dates = self._calendar_index.resolve_trading_dates(
            timestamps
        )

        return pd.Series(
            dates,
            index=timestamps.index,
            dtype="datetime64[ns]",
        )

    def _period_bounds(self, date, timeframe):

        n = timeframe.multiplier
        unit = timeframe.unit

        if unit == TimeframeUnit.DAY:

            anchor = pd.Timestamp("1970-01-01")
            offset = (date - anchor).days
            start = anchor + pd.Timedelta(
                days=(offset // n) * n
            )
            end = start + pd.Timedelta(days=n)

        elif unit == TimeframeUnit.WEEK:

            anchor = pd.Timestamp("1970-01-05")
            width = 7 * n
            offset = (date - anchor).days

            start = anchor + pd.Timedelta(
                days=(offset // width) * width
            )
            end = start + pd.Timedelta(days=width)

        elif unit in (
            TimeframeUnit.MONTH,
            TimeframeUnit.QUARTER,
            TimeframeUnit.YEAR,
        ):

            months = {
                TimeframeUnit.MONTH: 1,
                TimeframeUnit.QUARTER: 3,
                TimeframeUnit.YEAR: 12,
            }[unit] * n

            offset = (date.year - 1970) * 12 + date.month - 1

            start = (
                pd.Timestamp("1970-01-01")
                + pd.DateOffset(
                    months=(offset // months) * months
                )
            )

            end = start + pd.DateOffset(months=months)

        else:

            raise ValueError("Unsupported aggregation timeframe.")

        return start, end

    def _calculate_period_bounds(self, dates, timeframe):

        n = timeframe.multiplier
        unit = timeframe.unit

        if unit in (
            TimeframeUnit.DAY,
            TimeframeUnit.WEEK,
        ):

            if unit == TimeframeUnit.DAY:
                anchor = pd.Timestamp("1970-01-01")
                width = n
            else:
                anchor = pd.Timestamp("1970-01-05")
                width = 7 * n

            offsets = (dates - anchor).dt.days

            starts = anchor + pd.to_timedelta(
                (offsets // width) * width,
                unit="D",
            )

            ends = starts + pd.Timedelta(days=width)

        elif unit in (
            TimeframeUnit.MONTH,
            TimeframeUnit.QUARTER,
            TimeframeUnit.YEAR,
        ):

            width = {
                TimeframeUnit.MONTH: 1,
                TimeframeUnit.QUARTER: 3,
                TimeframeUnit.YEAR: 12,
            }[unit] * n

            offsets = (
                (dates.dt.year - 1970) * 12
                + dates.dt.month - 1
            )

            start_offsets = (offsets // width) * width
            end_offsets = start_offsets + width

            starts = pd.to_datetime({
                "year": 1970 + start_offsets // 12,
                "month": start_offsets % 12 + 1,
                "day": 1,
            })

            ends = pd.to_datetime({
                "year": 1970 + end_offsets // 12,
                "month": end_offsets % 12 + 1,
                "day": 1,
            })

        else:

            raise ValueError(
                "Unsupported aggregation timeframe."
            )

        return starts, ends

    def _align_source_periods(
        self,
        frame,
        source,
        target,
    ):

        if "status" in frame.columns:
            if not frame["status"].eq("completed").all():
                raise ValueError(
                    "Non-completed source bars are not supported."
                )

        required = {"period_start", "period_end"}

        if source.code == "1d" and not required.intersection(frame.columns):
            dates = (
                self._daily_trading_dates(frame["timestamp"])
                if self._alignment is not None else frame["_local_date"]
            )
            if dates.duplicated().any():
                raise ValueError("Duplicate trading dates.")
            return self._calculate_period_bounds(
                dates,
                target,
            )

        if not required.issubset(frame.columns):
            raise ValueError(
                "Explicit source period boundaries required."
            )

        starts = pd.to_datetime(
            frame["period_start"],
            errors="raise",
        )

        ends = pd.to_datetime(
            frame["period_end"],
            errors="raise",
        )

        if starts.isna().any() or ends.isna().any():
            raise ValueError("Missing source period boundaries.")

        if source.is_intraday:

            if self._alignment is None:
                raise ValueError("Intraday source requires a calendar.")

            if starts.dt.tz is None or ends.dt.tz is None:
                raise ValueError(
                    "Intraday boundaries must be timezone-aware."
                )

            starts = starts.dt.tz_convert("UTC")
            ends = ends.dt.tz_convert("UTC")

            if (ends <= starts).any():
                raise ValueError("Invalid source period.")
            if not starts.is_monotonic_increasing:
                raise ValueError("Unordered source periods.")
            if (starts < ends.shift(1)).any():
                raise ValueError("Overlapping source periods.")
            if ((frame["timestamp"] < starts) | (frame["timestamp"] >= ends)).any():
                raise ValueError("Timestamp outside source period.")

            aligned = self._alignment.align(frame, source.code)
            if (not starts.eq(aligned["target_start"]).all()
                    or not ends.eq(aligned["target_end"]).all()):
                raise ValueError("Invalid source session alignment.")

            if target.is_intraday:
                aligned = self._alignment.align(frame, target.code)
                return aligned["target_start"], aligned["target_end"]

            dates = pd.to_datetime(aligned["trading_date"], errors="raise")
            if dates.isna().any() or dates.dt.tz is not None or not dates.eq(dates.dt.normalize()).all():
                raise ValueError("Invalid calendar trading date.")
            return self._calculate_period_bounds(dates, target)

        else:

            if starts.dt.tz is not None or ends.dt.tz is not None:
                raise ValueError(
                    "Calendar boundaries must be local dates."
                )

            expected_start, expected_end = (
                self._calculate_period_bounds(
                    starts.dt.normalize(),
                    source,
                )
            )

            if (
                not starts.eq(expected_start).all()
                or not ends.eq(expected_end).all()
            ):
                raise ValueError(
                    "Invalid source calendar alignment."
                )

        if (ends <= starts).any():
            raise ValueError("Invalid source period.")

        if not starts.is_monotonic_increasing:
            raise ValueError("Unordered source periods.")

        if (starts < ends.shift(1)).any():
            raise ValueError("Overlapping source periods.")

        local_timestamps = (
            frame["timestamp"]
            .dt.tz_convert(self._timezone)
            .dt.tz_localize(None)
        )

        outside = (
            (local_timestamps < starts)
            | (local_timestamps >= ends)
        )
        if outside.any():
            if self._alignment is None:
                raise ValueError("Timestamp outside source period.")
            timestamps = frame.loc[outside, "timestamp"].reset_index(drop=True)
            dates = self._daily_trading_dates(timestamps)
            lower = starts.loc[outside].reset_index(drop=True)
            upper = ends.loc[outside].reset_index(drop=True)
            if (dates.isna().any() or dates.dt.tz is not None
                    or not dates.eq(dates.dt.normalize()).all()
                    or ((dates < lower) | (dates >= upper)).any()):
                raise ValueError("Timestamp outside source period.")

        target_starts, target_ends = (
            self._calculate_period_bounds(
                starts.dt.normalize(),
                target,
            )
        )

        if (
            (starts < target_starts)
            | (ends > target_ends)
        ).any():
            raise ValueError(
                "Source bar crosses target period boundary."
            )

        return target_starts, target_ends

    # ==============================================
    # OHLCV aggregation
    # ==============================================

    def aggregate(
        self,
        data: pd.DataFrame,
        interval: str,
    ) -> pd.DataFrame:

        timeframe = parse_timeframe(interval)

        if not isinstance(data, pd.DataFrame):
            raise TypeError("Input must be a DataFrame.")

        if "interval" not in data.columns:
            raise ValueError("Missing source interval.")

        if timeframe.is_intraday and self._alignment is None:
            raise ValueError("Intraday target requires a calendar.")

        if data.empty:
            source_code = "1d"
        else:

            if data["interval"].isna().any():
                raise ValueError("Missing source interval.")

            if data["interval"].nunique() != 1:
                raise ValueError("Mixed source intervals.")

            source_code = data["interval"].iloc[0]

        source = parse_timeframe(source_code)

        if not data.empty and not can_aggregate(source.code, timeframe.code):
            raise ValueError(
                f"Incompatible intervals: "
                f"{source.code} -> {timeframe.code}"
            )

        frame = self._prepare(data, source.code)

        columns = [
            *REQUIRED_COLUMNS,
            "period_start",
            "period_end",
            "available_at",
            "source_count",
        ]

        metadata_columns = [
            column
            for column in ("price_basis", "volume_unit")
            if column in frame.columns
        ]

        columns.extend(metadata_columns)

        if frame.empty:
            return pd.DataFrame(columns=columns)

        frame = frame.reset_index(drop=True)

        starts, ends = self._align_source_periods(
            frame,
            source,
            timeframe,
        )

        frame["period_start"] = starts
        frame["period_end"] = ends

        if "available_at" in frame.columns:

            values = frame["available_at"]

            if values.notna().any():

                parsed = pd.to_datetime(
                    values,
                    errors="raise",
                )

                if parsed.dt.tz is None:
                    raise ValueError(
                        "Timezone-aware availability required."
                    )

                frame["available_at"] = (
                    parsed.dt.tz_convert("UTC")
                )

            else:

                frame["available_at"] = pd.Series(
                    pd.NaT,
                    index=frame.index,
                    dtype="datetime64[ns, UTC]",
                )

        else:

            frame["available_at"] = pd.Series(
                pd.NaT,
                index=frame.index,
                dtype="datetime64[ns, UTC]",
            )

        aggregations = {
            "instrument_id": ("instrument_id", "first"),
            "timestamp": ("timestamp", "last"),
            "open": ("open", "first"),
            "high": ("high", "max"),
            "low": ("low", "min"),
            "close": ("close", "last"),
            "volume": ("volume", "sum"),
            "available_at": ("available_at", "max"),
            "source_count": ("timestamp", "size"),
            "_availability_count": ("available_at", "count"),
        }

        for column in metadata_columns:

            aggregations[column] = (column, "first")

        result = (
            frame.groupby(
                ["period_start", "period_end"],
                sort=True,
                as_index=False,
            )
            .agg(**aggregations)
        )

        incomplete = (
            result["_availability_count"]
            != result["source_count"]
        )

        result.loc[incomplete, "available_at"] = pd.NaT

        result["interval"] = timeframe.code

        return result[columns].reset_index(drop=True)


def get_kline_aggregator_info() -> dict:
    """
    取得 K 線聚合引擎資訊。

    @debug
    """

    return {
        "module": "kline_aggregator",
        "version": VERSION,
        "supported_units": ["m", "h", "d", "w", "M", "Q", "Y"],
        "supported_source_units": [
            "m", "h", "d", "w", "M", "Q", "Y"
        ],
        "multiple_source_timeframes": True,
        "source_boundary_validation": True,
        "intraday_target": True,
        "session_alignment": True,
        "custom_multiplier": True,
        "calendar_alignment": True,
        "vectorized_period_alignment": True,
        "vectorized_aggregation": True,
        "shared_calendar_index": True,
        "vectorized_trading_date_mapping": True,
        "completeness_validation": False,
        "point_in_time_validation": False,
    }
