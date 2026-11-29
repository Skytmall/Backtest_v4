"""
Incremental Executor

負責執行增量下載計畫及管理任務執行結果。

不直接依賴資料供應商、下載器及資料庫。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from time import perf_counter
from typing import Any, Callable


EXECUTOR_VERSION = "1.0.0"


def _now() -> str:
    """取得目前 UTC 時間。"""

    return datetime.now(timezone.utc).isoformat()


# ==================================================
# 下載計畫驗證
# ==================================================

def _validate_plan(plan: dict) -> None:
    """在執行任何任務前驗證完整下載計畫。"""

    if not isinstance(plan, dict):
        raise TypeError("Plan must be a dictionary.")

    status = plan["status"]
    tasks = plan["tasks"]

    if status not in (
        "planned",
        "no_download_required",
        "verification_required",
    ):
        raise ValueError("Invalid plan status.")

    if not isinstance(tasks, list):
        raise TypeError("Tasks must be a list.")

    if plan["task_count"] != len(tasks):
        raise ValueError("Task count mismatch.")

    if status == "planned" and not tasks:
        raise ValueError("Planned tasks cannot be empty.")

    if status != "planned" and tasks:
        raise ValueError("Unexpected download tasks.")

    previous_end = None
    total_days = 0

    for task in tasks:

        start = date.fromisoformat(task["start"])
        end = date.fromisoformat(task["end"])

        if start >= end:
            raise ValueError("Invalid task range.")

        if previous_end is not None:

            if start < previous_end:
                raise ValueError(
                    "Overlapping or unordered tasks."
                )

        total_days += (end - start).days
        previous_end = end

    if total_days != plan["total_calendar_days"]:
        raise ValueError("Calendar day count mismatch.")


# ==================================================
# 下載計畫執行
# ==================================================

def execute_download_plan(
    plan: dict,
    handler: Callable[..., dict],
    continue_on_error: bool = True,
) -> dict[str, Any]:
    """
    執行增量下載計畫。

    handler:
        外部傳入的任務執行函式。

        接收 start、end 兩個參數，
        並回傳包含 status 的字典。

    continue_on_error:
        單一任務失敗後是否繼續執行。

    Returns:
        完整執行結果及任務統計。
    """

    _validate_plan(plan)

    if not callable(handler):
        raise TypeError("Handler must be callable.")

    if type(continue_on_error) is not bool:
        raise TypeError(
            "continue_on_error must be a boolean."
        )

    started_at = _now()
    started = perf_counter()

    results = []

    succeeded = 0
    failed = 0
    skipped = 0

    stopped = False

    for index, task in enumerate(plan["tasks"], start=1):

        record = {
            "task_id": index,
            "start": task["start"],
            "end": task["end"],
        }

        if stopped:

            record["status"] = "skipped"
            results.append(record)

            skipped += 1
            continue

        task_started = perf_counter()

        try:

            result = handler(
                start=task["start"],
                end=task["end"],
            )

            if not isinstance(result, dict):
                raise TypeError(
                    "Handler must return a dictionary."
                )

            if result.get("status") not in (
                "saved",
                "duplicate",
            ):
                raise ValueError(
                    "Unexpected handler result status."
                )

            record["status"] = "succeeded"
            record["result"] = result

            succeeded += 1

        except Exception as error:

            record["status"] = "failed"
            record["error"] = str(error)
            record["error_type"] = type(error).__name__

            failed += 1

            if not continue_on_error:
                stopped = True

        record["elapsed"] = (
            perf_counter() - task_started
        )

        results.append(record)

    if plan["status"] != "planned":
        status = plan["status"]

    elif failed == 0:
        status = "completed"

    elif succeeded == 0:
        status = "failed"

    else:
        status = "partially_completed"

    return {
        "status": status,

        "started_at": started_at,
        "completed_at": _now(),
        "elapsed": perf_counter() - started,

        "statistics": {
            "total_tasks": len(plan["tasks"]),
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped,
        },

        "results": results,
    }


# ==================================================
# 模組資訊
# ==================================================

def get_executor_info() -> dict[str, Any]:
    """
    取得增量下載執行器資訊。

    @debug
    """

    return {
        "module": "incremental_executor",
        "version": EXECUTOR_VERSION,

        "supported_features": [
            "download_plan_validation",
            "sequential_task_execution",
            "external_handler",
            "task_result_tracking",
            "partial_failure_handling",
            "continue_on_error",
            "execution_statistics",
        ],

        "limitations": [
            "尚未支援平行下載",
            "尚未支援任務進度永久儲存",
            "尚未支援中斷後自動恢復",
            "不負責資料完整性驗證",
            "不直接操作資料庫",
        ],
    }