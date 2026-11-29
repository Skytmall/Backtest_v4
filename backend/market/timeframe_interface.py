"""
Timeframe Interface

統一時間尺度定義、解析及驗證。
"""

from __future__ import annotations

import re

from dataclasses import dataclass
from enum import Enum
from typing import Any


VERSION = "1.1.0"


class TimeframeUnit(str, Enum):

    MINUTE = "m"
    HOUR = "h"
    DAY = "d"
    WEEK = "w"
    MONTH = "M"
    QUARTER = "Q"
    YEAR = "Y"


@dataclass(frozen=True, slots=True)
class Timeframe:

    multiplier: int
    unit: TimeframeUnit

    def __post_init__(self):

        if type(self.multiplier) is not int:
            raise TypeError("Multiplier must be an integer.")

        if self.multiplier <= 0:
            raise ValueError("Multiplier must be positive.")

        if not isinstance(self.unit, TimeframeUnit):
            raise TypeError("Invalid timeframe unit.")

    @property
    def code(self) -> str:

        return f"{self.multiplier}{self.unit.value}"

    @property
    def is_intraday(self) -> bool:

        return self.unit in (
            TimeframeUnit.MINUTE,
            TimeframeUnit.HOUR,
        )

    @property
    def is_calendar_based(self) -> bool:

        return not self.is_intraday

    def to_dict(self) -> dict[str, Any]:

        return {
            "code": self.code,
            "multiplier": self.multiplier,
            "unit": self.unit.value,
            "is_intraday": self.is_intraday,
            "is_calendar_based": self.is_calendar_based,
        }

    def __str__(self) -> str:

        return self.code


def parse_timeframe(code: str) -> Timeframe:

    if not isinstance(code, str):
        raise TypeError("Timeframe code must be a string.")

    match = re.fullmatch(
        r"([1-9][0-9]*)([mhdwMQY])",
        code,
    )

    if match is None:
        raise ValueError(
            f"Invalid timeframe code: {code}"
        )

    multiplier, unit = match.groups()

    return Timeframe(
        multiplier=int(multiplier),
        unit=TimeframeUnit(unit),
    )


def can_aggregate(
    source_interval: str,
    target_interval: str,
) -> bool:
    """
    判斷來源時間尺度是否具有聚合至目標時間尺度的可能性。

    此函式僅驗證時間尺度相容性，
    不代表實際 K 線的時間邊界及資料完整性已通過驗證。

    @debug
    """

    source = parse_timeframe(source_interval)
    target = parse_timeframe(target_interval)

    if source == target:
        return True

    fixed_units = {
        TimeframeUnit.MINUTE: 1,
        TimeframeUnit.HOUR: 60,
    }

    calendar_day_units = {
        TimeframeUnit.DAY: 1,
        TimeframeUnit.WEEK: 7,
    }

    calendar_month_units = {
        TimeframeUnit.MONTH: 1,
        TimeframeUnit.QUARTER: 3,
        TimeframeUnit.YEAR: 12,
    }

    # Intraday source

    if source.is_intraday:

        if target.is_intraday:

            source_width = (
                source.multiplier
                * fixed_units[source.unit]
            )

            target_width = (
                target.multiplier
                * fixed_units[target.unit]
            )

            return (
                target_width >= source_width
                and target_width % source_width == 0
            )

        return True

    # Calendar source cannot generate intraday bars

    if target.is_intraday:
        return False

    # Daily source

    if source.unit == TimeframeUnit.DAY:

        if target.unit == TimeframeUnit.DAY:

            return (
                target.multiplier >= source.multiplier
                and target.multiplier % source.multiplier == 0
            )

        return source.multiplier == 1

    # Weekly source

    if source.unit == TimeframeUnit.WEEK:

        if target.unit != TimeframeUnit.WEEK:
            return False

        return (
            target.multiplier >= source.multiplier
            and target.multiplier % source.multiplier == 0
        )

    # Monthly, quarterly and yearly source

    if source.unit in calendar_month_units:

        if target.unit not in calendar_month_units:
            return False

        source_width = (
            source.multiplier
            * calendar_month_units[source.unit]
        )

        target_width = (
            target.multiplier
            * calendar_month_units[target.unit]
        )

        return (
            target_width >= source_width
            and target_width % source_width == 0
        )

    return False


def describe_timeframe(code: str) -> dict[str, Any]:
    """
    解析時間尺度定義。

    @debug
    """

    return parse_timeframe(code).to_dict()


def get_timeframe_interface_info() -> dict[str, Any]:
    """
    取得時間尺度介面資訊。

    @debug
    """

    return {
        "module": "timeframe_interface",
        "version": VERSION,
        "supported_units": [
            unit.value for unit in TimeframeUnit
        ],
        "custom_multiplier": True,
        "case_sensitive": True,
        "aggregation": False,
        "aggregation_compatibility": True,
        "boundary_validation": False,
    }
