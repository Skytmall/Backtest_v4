
"""Optional backtest stage profiling for Backtest_v4."""

from __future__ import annotations

import os

from contextvars import ContextVar
from contextlib import contextmanager
from time import perf_counter_ns, process_time_ns
from dataclasses import dataclass, field
from threading import get_native_id


__version__ = "1.1.0"


_active_profiler = ContextVar(
    "backtest_active_profiler",
    default=None,
)


# ==========================================
# Stage statistics
# ==========================================

@dataclass
class StageStatistics:

    calls: int = 0

    total_ns: int = 0

    min_ns: int | None = None

    max_ns: int = 0

    def update(self, elapsed_ns):

        self.calls += 1

        self.total_ns += elapsed_ns

        self.max_ns = max(
            self.max_ns,
            elapsed_ns,
        )

        if self.min_ns is None:

            self.min_ns = elapsed_ns

        else:

            self.min_ns = min(
                self.min_ns,
                elapsed_ns,
            )

    def to_dict(self):

        return {
            "calls": self.calls,

            "total_seconds": (
                self.total_ns / 1e9
            ),

            "mean_seconds": (
                self.total_ns
                / self.calls
                / 1e9
                if self.calls else None
            ),

            "min_seconds": (
                self.min_ns / 1e9
                if self.min_ns is not None
                else None
            ),

            "max_seconds": (
                self.max_ns / 1e9
            ),
        }


# ==========================================
# Per-task profiler
# ==========================================

@dataclass
class BacktestProfiler:

    stages: dict = field(
        default_factory=dict
    )

    counters: dict = field(
        default_factory=dict
    )

    pid: int = field(
        default_factory=os.getpid
    )

    thread_id: int = field(
        default_factory=get_native_id
    )

    def record(
        self,
        name,
        elapsed_ns,
    ):

        if name not in self.stages:

            self.stages[name] = (
                StageStatistics()
            )

        self.stages[name].update(
            elapsed_ns
        )

    def count(
        self,
        name,
        amount=1,
    ):

        self.counters[name] = (
            self.counters.get(name, 0)
            + amount
        )

    def report(self):

        return {
            "pid": self.pid,

            "thread_id": self.thread_id,

            "worker_id": (
                f"{self.pid}:{self.thread_id}"
            ),

            "stages": {
                name: stage.to_dict()

                for name, stage
                in self.stages.items()
            },

            "counters": dict(
                self.counters
            ),
        }


# ==========================================
# Context management
# ==========================================

@contextmanager
def activate_profiler(profiler):

    token = _active_profiler.set(
        profiler
    )

    try:

        yield profiler

    finally:

        _active_profiler.reset(
            token
        )


def get_active_profiler():

    return _active_profiler.get()


def profiling_enabled():

    return (
        get_active_profiler()
        is not None
    )


# ==========================================
# Stage timing
# ==========================================

@contextmanager
def profile_stage(name):

    profiler = get_active_profiler()

    if profiler is None:

        yield

        return

    start = perf_counter_ns()

    try:

        yield

    finally:

        profiler.record(
            name,

            perf_counter_ns() - start,
        )


def profile_count(
    name,
    amount=1,
):

    profiler = get_active_profiler()

    if profiler is not None:

        profiler.count(
            name,
            amount,
        )


# ==========================================
# Profile aggregation
# ==========================================

def aggregate_profiles(profiles):

    stages = {}

    workers = {}

    counters = {}

    for profile in profiles:

        pid = profile["pid"]

        thread_id = profile.get(
            "thread_id"
        )

        worker_id = profile.get(
            "worker_id",
            str(pid),
        )

        worker = workers.setdefault(
            worker_id,
            {
                "pid": pid,
                "thread_id": thread_id,
                "worker_id": worker_id,
                "tasks": 0,
                "task_seconds": 0.0,
                "cpu_seconds": 0.0,
            },
        )

        worker["tasks"] += 1

        worker["task_seconds"] += (
            profile.get(
                "task_seconds", 0.0
            )
        )

        worker["cpu_seconds"] += (
            profile.get(
                "cpu_seconds", 0.0
            )
        )

        for name, values in (
            profile["stages"].items()
        ):

            row = stages.setdefault(
                name,
                {
                    "stage": name,
                    "calls": 0,
                    "total_seconds": 0.0,
                    "min_seconds": None,
                    "max_seconds": 0.0,
                },
            )

            row["calls"] += (
                values["calls"]
            )

            row["total_seconds"] += (
                values["total_seconds"]
            )

            minimum = values[
                "min_seconds"
            ]

            if minimum is not None:

                if row["min_seconds"] is None:

                    row["min_seconds"] = minimum

                else:

                    row["min_seconds"] = min(
                        row["min_seconds"],
                        minimum,
                    )

            row["max_seconds"] = max(
                row["max_seconds"],
                values["max_seconds"],
            )

        for name, value in (
            profile["counters"].items()
        ):

            counters[name] = (
                counters.get(name, 0)
                + value
            )

    for row in stages.values():

        row["mean_seconds"] = (
            row["total_seconds"]
            / row["calls"]
            if row["calls"] else None
        )

    return {
        "task_count": len(profiles),

        "worker_count": len(workers),

        "total_task_seconds": sum(
            row["task_seconds"]
            for row in workers.values()
        ),

        "total_cpu_seconds": sum(
            row["cpu_seconds"]
            for row in workers.values()
        ),

        "max_worker_task_seconds": max(
            (
                row["task_seconds"]
                for row in workers.values()
            ),
            default=0.0,
        ),

        "stages": sorted(
            stages.values(),

            key=lambda row: (
                row["total_seconds"]
            ),

            reverse=True,
        ),

        "workers": list(
            workers.values()
        ),

        "counters": counters,
    }


# ==========================================
# Debug interface
# ==========================================

def get_backtest_profiler_info():

    """Describe profiler capabilities.

    @debug
    """

    return {
        "module": "backtest_profiler",

        "version": __version__,

        "optional": True,

        "clock": "perf_counter_ns",

        "cpu_clock": "process_time_ns",

        "thread_identity": True,

        "worker_identity": "pid:thread_id",

        "thread_aware_aggregation": True,

        "worker_local": True,

        "nested_stages": True,

        "aggregates_worker_statistics": True,

        "changes_backtest_results": False,

        "external_dependencies": False,
    }
