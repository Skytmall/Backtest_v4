"""
Test Manager

負責測試探索、執行、結果驗證及統計。
使用 Python 內建的 unittest。
"""

from __future__ import annotations

import io
import sys
import json
import unittest
import argparse
from contextlib import redirect_stdout

from pathlib import Path
from time import perf_counter
from typing import Any


VERSION = "1.0.1"

ROOT = Path(__file__).resolve().parents[2]
TEST_ROOT = ROOT / "tests"


# ==================================================
# Test discovery
# ==================================================

def _discover():
    loader = unittest.TestLoader()

    suite = loader.discover(
        start_dir=str(TEST_ROOT),
        pattern="test_*.py",
        top_level_dir=str(ROOT),
    )

    return suite, loader.errors


def _flatten(suite):

    for item in suite:

        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)

        else:
            yield item


def discover_tests() -> dict[str, Any]:
    """
    自動探索測試項目。

    @debug
    """

    suite, errors = _discover()

    tests = [
        test.id()
        for test in _flatten(suite)
    ]

    return {
        "status": "failed" if errors else "completed",
        "count": len(tests),
        "tests": tests,
        "errors": errors,
    }


# ==================================================
# Test execution
# ==================================================

def run_tests(
    target: str | None = None,
    verbosity: int = 1,
) -> dict[str, Any]:
    """
    執行全部或指定測試。

    @debug
    """

    started = perf_counter()

    suite, discovery_errors = _discover()

    if discovery_errors:
        return {
            "status": "failed",
            "target": target,
            "discovery_errors": discovery_errors,
            "elapsed_seconds": round(
                perf_counter() - started, 4
            ),
        }

    # Filter tests

    if target is not None:

        suite = unittest.TestSuite([
            test
            for test in _flatten(suite)
            if (
                test.id() == target
                or test.id().startswith(target + ".")
            )
        ])

    selected = suite.countTestCases()

    if selected == 0:

        return {
            "status": "no_tests",
            "target": target,
            "total": 0,
            "elapsed_seconds": round(
                perf_counter() - started, 4
            ),
        }

    # Execute tests

    output = io.StringIO()

    runner = unittest.TextTestRunner(
        stream=output,
        verbosity=verbosity,
    )

    result = runner.run(suite)

    failures = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    expected_failures = len(result.expectedFailures)
    unexpected_successes = len(result.unexpectedSuccesses)

    passed = (
        result.testsRun
        - failures
        - errors
        - skipped
        - expected_failures
        - unexpected_successes
    )

    return {
        "module": "test_manager",
        "version": VERSION,
        "status": (
            "passed" if result.wasSuccessful()
            else "failed"
        ),
        "target": target,
        "selected": selected,
        "total": result.testsRun,
        "passed": max(0, passed),
        "failed": failures,
        "errors": errors,
        "skipped": skipped,
        "expected_failures": expected_failures,
        "unexpected_successes": unexpected_successes,

        "elapsed_seconds": round(
            perf_counter() - started, 4
        ),

        "failure_details": [
            {
                "test": test.id(),
                "message": message,
            }
            for test, message in result.failures
        ],

        "error_details": [
            {
                "test": test.id(),
                "message": message,
            }
            for test, message in result.errors
        ],

        "output": output.getvalue(),
    }


# ==================================================
# Module information
# ==================================================

def get_test_manager_info() -> dict[str, Any]:
    """
    取得 Test Manager 資訊。

    @debug
    """

    return {
        "module": "test_manager",
        "version": VERSION,
        "framework": "unittest",

        "supported_features": [
            "automatic_test_discovery",
            "batch_execution",
            "targeted_execution",
            "assertion_validation",
            "test_statistics",
            "failure_reporting",
            "execution_time",
        ],

        "limitations": [
            "不自動生成測試案例",
            "尚未支援平行測試",
            "尚未支援歷史紀錄",
            "尚未支援相依性測試篩選",
            "測試程式具有一般 Python 執行權限",
        ],
    }


# ==================================================
# Command line
# ==================================================

def main() -> int:

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--list",
        action="store_true",
    )

    parser.add_argument(
        "--target",
        default=None,
    )

    args = parser.parse_args()

    # Keep stdout reserved for JSON.
    with redirect_stdout(sys.stderr):
        if args.list:
            report = discover_tests()

        else:
            report = run_tests(
                target=args.target
            )

    print(json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
    ))

    return {
        "passed": 0,
        "completed": 0,
        "failed": 1,
        "no_tests": 2,
    }.get(report["status"], 1)


if __name__ == "__main__":
    sys.exit(main())