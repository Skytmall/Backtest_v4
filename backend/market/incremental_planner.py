"""
Incremental Planner

根據資料涵蓋範圍分析結果建立增量下載計畫。

不負責資料下載、儲存及交易日判定。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


PLANNER_VERSION = "1.0.0"


def _merge_ranges(
    ranges: list[dict],
) -> list[dict]:
    """合併重疊及相鄰的日期區間。"""

    intervals = []

    for item in ranges:

        start = date.fromisoformat(item["start"])
        end = date.fromisoformat(item["end"])

        if start >= end:
            raise ValueError("Invalid date range.")

        intervals.append((start, end))

    intervals.sort()

    merged = []

    for start, end in intervals:

        if not merged or start > merged[-1][1]:
            merged.append([start, end])

        else:
            merged[-1][1] = max(
                merged[-1][1], end
            )

    return [
        {
            "start": start.isoformat(),
            "end": end.isoformat(),
        }
        for start, end in merged
    ]


def _dates_to_ranges(
    dates: list[str],
) -> list[dict]:
    """將個別日期轉換為連續日期區間。"""

    ranges = []

    for value in dates:

        day = date.fromisoformat(value)

        ranges.append({
            "start": day.isoformat(),
            "end": (
                day + timedelta(days=1)
            ).isoformat(),
        })

    return _merge_ranges(ranges)


def _split_ranges(
    ranges: list[dict],
    max_days: int | None,
) -> list[dict]:
    """依照單次下載天數限制切割區間。"""

    if max_days is None:
        return ranges

    if type(max_days) is not int or max_days <= 0:
        raise ValueError("max_days must be a positive integer.")

    result = []

    for item in ranges:

        cursor = date.fromisoformat(item["start"])
        end = date.fromisoformat(item["end"])

        while cursor < end:

            next_date = cursor + timedelta(
                days=min(max_days, (end - cursor).days)
            )

            result.append({
                "start": cursor.isoformat(),
                "end": next_date.isoformat(),
            })

            cursor = next_date

    return result


def create_download_plan(
    coverage: dict,
    include_unverified: bool = False,
    max_days: int | None = None,
) -> dict[str, Any]:
    """
    根據 Coverage 結果建立下載計畫。

    include_unverified:
        是否允許下載尚未確認為實際缺漏的區間。

    max_days:
        單次下載最大日曆天數。
        None 表示不限制。

    @debug
    """

    if not isinstance(coverage, dict):
        raise TypeError("Coverage must be a dictionary.")

    verified = coverage["completeness_verified"]

    if type(verified) is not bool:
        raise TypeError("Invalid verification status.")

    if verified:

        ranges = _dates_to_ranges(
            coverage["missing_trading_dates"]
        )

        basis = "expected_dates"

    elif include_unverified:

        ranges = _merge_ranges(
            coverage["candidate_ranges"]
        )

        basis = "unverified_ranges"

    else:

        ranges = []
        basis = "unverified_ranges_blocked"

    tasks = _split_ranges(
        ranges,
        max_days,
    )

    total_days = sum(
        (
            date.fromisoformat(item["end"])
            - date.fromisoformat(item["start"])
        ).days

        for item in tasks
    )

    if tasks:
        status = "planned"

    elif not verified and not include_unverified:
        status = "verification_required"

    else:
        status = "no_download_required"

    return {
        "status": status,
        "basis": basis,
        "completeness_verified": verified,
        "task_count": len(tasks),
        "total_calendar_days": total_days,
        "tasks": tasks,
    }


def get_planner_info() -> dict[str, Any]:
    """
    取得增量下載規劃器資訊。

    @debug
    """

    return {
        "module": "incremental_planner",
        "version": PLANNER_VERSION,

        "supported_features": [
            "incremental_download_planning",
            "multiple_date_ranges",
            "overlapping_range_merging",
            "adjacent_range_merging",
            "download_range_splitting",
            "verified_gap_planning",
            "unverified_gap_control",
        ],

        "limitations": [
            "不執行實際下載",
            "不判定市場交易日",
            "不管理歷史下載紀錄",
            "目前僅支援日級下載規劃",
        ],
    }