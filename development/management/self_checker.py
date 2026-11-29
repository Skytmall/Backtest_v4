"""
Self Checker

負責專案基礎自檢，不執行正式運算模組。
"""

from __future__ import annotations

import json
import os
import sys
import tokenize
import argparse
import subprocess

from pathlib import Path
from time import perf_counter
from typing import Any


VERSION = "1.0.0"

ROOT = Path(__file__).resolve().parents[2]

EXCLUDED_DIRECTORIES = frozenset({
    ".venv",
    "venv",
    ".git",
    ".vscode",
    "__pycache__",
    "site-packages",
    ".package_test_envs",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "build",
    "dist",
    "data",
    "logs",
    "metadata",
})


# ==================================================
# File discovery
# ==================================================

def _discover_files(
    root: Path,
) -> list[Path]:

    files = []

    for current, directories, filenames in os.walk(root):

        directories[:] = [
            name for name in directories
            if name not in EXCLUDED_DIRECTORIES
        ]

        for name in filenames:

            if name.endswith(".py"):
                files.append(Path(current) / name)

    return sorted(files)


# ==================================================
# Syntax check
# ==================================================

def check_syntax(
    path: str | None = None,
) -> dict[str, Any]:
    """
    檢查指定檔案、目錄或整個專案的 Python 語法。

    @debug
    """

    started = perf_counter()

    target = (
        ROOT if path is None
        else (ROOT / path).resolve()
    )

    if not target.is_relative_to(ROOT):
        raise ValueError("Path is outside project.")

    if not target.exists():
        raise FileNotFoundError(str(target))

    if target.is_file():

        if target.suffix != ".py":
            raise ValueError("Not a Python file.")

        files = [target]

    else:
        files = _discover_files(target)

    errors = []

    for file in files:

        try:

            with tokenize.open(file) as source:
                content = source.read()

            compile(
                content,
                str(file),
                "exec",
                dont_inherit=True,
            )

        except (
            SyntaxError,
            UnicodeError,
            OSError,
            ValueError,
        ) as error:

            errors.append({
                "file": str(file.relative_to(ROOT)),
                "line": getattr(error, "lineno", None),
                "type": type(error).__name__,
                "message": str(error),
            })

    return {
        "status": (
            "failed" if errors else
            "no_files" if not files else
            "passed"
        ),
        "files_checked": len(files),
        "passed": len(files) - len(errors),
        "failed": len(errors),
        "elapsed_seconds": round(
            perf_counter() - started, 4
        ),
        "errors": errors,
    }


# ==================================================
# Environment check
# ==================================================

def check_environment() -> dict[str, Any]:
    """
    確認目前 Python 執行環境。

    @debug
    """

    expected = (ROOT / ".venv").resolve()
    current = Path(sys.prefix).resolve()

    return {
        "status": (
            "passed" if current == expected else "warning"
        ),
        "python_version": sys.version.split()[0],
        "executable": sys.executable,
        "environment": str(current),
        "virtual_environment": (
            sys.prefix != sys.base_prefix
        ),
        "project_environment": current == expected,
    }


# ==================================================
# Package conflict check
# ==================================================

def check_package_conflicts() -> dict[str, Any]:
    """
    檢查已安裝套件的相依性衝突。

    @debug
    """

    started = perf_counter()

    try:

        process = subprocess.run(
            [sys.executable, "-m", "pip", "check"],
            capture_output=True,
            text=True,
            timeout=60,
        )

        result = {
            "status": (
                "passed" if process.returncode == 0
                else "failed"
            ),
            "returncode": process.returncode,
            "output": process.stdout.strip(),
            "errors": process.stderr.strip(),
        }

    except (OSError, subprocess.TimeoutExpired) as error:

        result = {
            "status": "failed",
            "errors": str(error),
        }

    result["elapsed_seconds"] = round(
        perf_counter() - started, 4
    )

    return result


# ==================================================
# Unified self check
# ==================================================

def run_self_check(
    path: str | None = None,
    check_packages: bool = False,
) -> dict[str, Any]:
    """
    執行基礎自檢。

    @debug
    """

    started = perf_counter()

    checks = {
        "syntax": check_syntax(path),
        "environment": check_environment(),
    }

    if check_packages:
        checks["packages"] = check_package_conflicts()

    statuses = [
        result["status"]
        for result in checks.values()
    ]

    if "failed" in statuses:
        status = "failed"
    elif any(value != "passed" for value in statuses):
        status = "warning"
    else:
        status = "passed"

    return {
        "module": "self_checker",
        "version": VERSION,
        "status": status,
        "elapsed_seconds": round(
            perf_counter() - started, 4
        ),
        "checks": checks,
    }


# ==================================================
# Module information
# ==================================================

def get_self_checker_info() -> dict[str, Any]:
    """
    取得 Self Checker 資訊。

    @debug
    """

    return {
        "module": "self_checker",
        "version": VERSION,
        "supported_features": [
            "syntax_check",
            "environment_check",
            "optional_package_check",
            "recursive_file_discovery",
            "targeted_file_check",
            "execution_time_statistics",
        ],
        "limitations": [
            "不驗證數值正確性",
            "不執行受檢模組",
            "不驗證所有執行階段錯誤",
            "不自動修正程式",
        ],
    }


# ==================================================
# Command line
# ==================================================

def main() -> int:

    parser = argparse.ArgumentParser()

    parser.add_argument("--path", default=None)

    parser.add_argument(
        "--packages",
        action="store_true",
    )

    args = parser.parse_args()

    report = run_self_check(
        path=args.path,
        check_packages=args.packages,
    )

    print(json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
    ))

    return {
        "passed": 0,
        "warning": 2,
        "failed": 1,
    }[report["status"]]


if __name__ == "__main__":
    sys.exit(main())