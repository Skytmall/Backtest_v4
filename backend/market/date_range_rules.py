
"""Calendar-aware history date rules for Backtest_v4.

Version: 1.0.0
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date


__version__ = "1.0.0"

ANNIVERSARY = "anniversary"
YEAR_START = "year_start"

START_RULES = frozenset((ANNIVERSARY, YEAR_START))


def resolve_start_date(
    end_date: date,
    years: int,
    start_rule: str = ANNIVERSARY,
) -> date:
    """Resolve a historical start date using calendar years.

    anniversary:
        Same month and day N calendar years earlier.
        February 29 maps to February 28 in a non-leap year.

    year_start:
        January 1 of the year N years earlier.

    The end date must be supplied explicitly by the caller.
    """
    if not isinstance(end_date, date):
        raise TypeError("end_date must be a date.")

    if isinstance(years, bool) or not isinstance(years, int):
        raise TypeError("years must be an integer.")

    if years <= 0:
        raise ValueError("years must be positive.")

    if start_rule not in START_RULES:
        raise ValueError(
            f"Unsupported start rule: {start_rule!r}"
        )

    target_year = end_date.year - years

    if target_year < 1:
        raise ValueError(
            "Requested history exceeds the supported calendar."
        )

    if start_rule == YEAR_START:
        return date(target_year, 1, 1)

    day = min(
        end_date.day,
        monthrange(target_year, end_date.month)[1],
    )

    return date(target_year, end_date.month, day)
