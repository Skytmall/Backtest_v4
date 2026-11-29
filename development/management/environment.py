"""Development-tool environment validation and dependency management."""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import re
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"
RELAUNCH_FLAG = "BACKTEST_V4_ENV_RELAUNCHED"


def read_requirements(path: Path = REQUIREMENTS_FILE) -> list[dict[str, str]]:
    """Read distribution names and version specifiers from requirements.txt."""

    requirements: list[dict[str, str]] = []
    if not path.is_file():
        raise FileNotFoundError(f"Requirements file not found: {path}")

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(("-r", "--")):
            continue
        line = line.split(";", 1)[0].strip()
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(.*)$", line)
        if match is None:
            raise ValueError(f"Unsupported requirement line: {raw_line}")
        requirements.append({"distribution": match.group(1), "specifier": match.group(2).strip()})
    return requirements


def _import_names_by_distribution() -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for import_name, distributions in importlib.metadata.packages_distributions().items():
        for distribution in distributions:
            mapping.setdefault(distribution.lower().replace("-", "_"), []).append(import_name)
    return {name: sorted(set(import_names)) for name, import_names in mapping.items()}


def _version_key(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", value)) or (0,)


def _version_satisfies(installed: str, specifier: str) -> bool:
    """Check common PEP 440 operators without adding a runtime dependency."""

    if not specifier:
        return True
    installed_key = _version_key(installed)
    for item in specifier.split(","):
        item = item.strip()
        match = re.match(r"^(===|==|!=|~=|>=|<=|>|<)\s*([^\s]+)$", item)
        if match is None:
            return False
        operator, expected = match.groups()
        expected_key = _version_key(expected)
        if operator in {"==", "==="} and installed != expected:
            return False
        if operator == "!=" and installed == expected:
            return False
        if operator == ">=" and installed_key < expected_key:
            return False
        if operator == "<=" and installed_key > expected_key:
            return False
        if operator == ">" and installed_key <= expected_key:
            return False
        if operator == "<" and installed_key >= expected_key:
            return False
        if operator == "~=" and (installed_key < expected_key or installed_key[:1] != expected_key[:1]):
            return False
    return True


def check_requirements(path: Path = REQUIREMENTS_FILE) -> dict[str, Any]:
    """Check each declared distribution and its importable module."""

    requirements = read_requirements(path)
    import_mapping = _import_names_by_distribution()
    packages: dict[str, Any] = {}
    errors: list[str] = []

    for requirement in requirements:
        distribution = requirement["distribution"]
        key = distribution.lower().replace("-", "_")
        import_names = import_mapping.get(key, [re.sub(r"[-.]", "_", distribution)])
        installed_version: str | None = None
        available = False
        import_name: str | None = None
        error_text = ""
        try:
            installed_version = importlib.metadata.version(distribution)
            for candidate in import_names:
                try:
                    importlib.import_module(candidate)
                    import_name = candidate
                    available = True
                    break
                except Exception as error:
                    error_text = str(error)
        except importlib.metadata.PackageNotFoundError:
            error_text = "distribution is not installed"

        version_matches = installed_version is not None and _version_satisfies(installed_version, requirement["specifier"])
        package_report = {
            "distribution": distribution,
            "import_name": import_name,
            "import_candidates": import_names,
            "required": requirement["specifier"],
            "installed": installed_version,
            "available": available,
            "version_matches": version_matches,
            "error": error_text,
        }
        packages[distribution] = package_report
        if not available:
            errors.append(f"{distribution} cannot be imported as {', '.join(import_names)}: {error_text}")
        if installed_version is None:
            errors.append(f"{distribution} is not installed")
        elif not version_matches:
            errors.append(f"{distribution} version {installed_version} does not satisfy {requirement['specifier'] or 'any version'}")

    return {"requirements_file": str(path), "packages": packages, "errors": errors, "valid": not errors}


def generate_requirements(path: Path = REQUIREMENTS_FILE) -> Path:
    """Explicitly regenerate a pinned requirements file from installed distributions."""

    distributions = sorted(
        ((distribution.metadata["Name"], distribution.version) for distribution in importlib.metadata.distributions() if distribution.metadata.get("Name")),
        key=lambda item: item[0].lower(),
    )
    path.write_text("".join(f"{name}=={version}\n" for name, version in distributions), encoding="utf-8")
    return path


def check_environment() -> dict[str, Any]:
    """Return interpreter, dependency, and package validation details."""

    report: dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "python_executable": str(Path(sys.executable).resolve()),
        "expected_executable": str(EXPECTED_PYTHON.resolve()),
        "virtual_environment": sys.prefix != sys.base_prefix,
        "packages": {},
        "errors": [],
        "valid": False,
    }
    if EXPECTED_PYTHON.is_file() and Path(sys.executable).resolve() != EXPECTED_PYTHON.resolve():
        report["errors"].append("The project virtual-environment interpreter is not active.")
    if not report["virtual_environment"]:
        report["errors"].append("The current interpreter is not running inside a virtual environment.")
    try:
        dependency_report = check_requirements()
        report["packages"] = dependency_report["packages"]
        report["errors"].extend(dependency_report["errors"])
    except Exception as error:
        report["errors"].append(str(error))
    report["valid"] = not report["errors"]
    return report


def check_tkinter() -> dict[str, Any]:
    """Validate that Tkinter can create and destroy a GUI root window."""

    report: dict[str, Any] = {"available": False, "error": ""}
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.destroy()
        report["available"] = True
    except Exception as error:
        report["error"] = str(error)
    return report


def _print_failure(report: dict[str, Any], *, tkinter_report: dict[str, Any] | None = None) -> None:
    print("=== Backtest_v4 development environment check failed ===")
    print("Current Python:", report["python_executable"])
    print("Expected Python:", report["expected_executable"])
    for error in report["errors"]:
        print("[ERROR]", error)
    if tkinter_report is not None and not tkinter_report["available"]:
        print("[ERROR] Tkinter is unavailable:", tkinter_report["error"])


def ensure_environment(*, gui: bool = False) -> None:
    """Validate the environment, relaunch once when a project venv exists."""

    report = check_environment()
    wrong_interpreter = EXPECTED_PYTHON.is_file() and Path(sys.executable).resolve() != EXPECTED_PYTHON.resolve()
    if wrong_interpreter and os.environ.get(RELAUNCH_FLAG) != "1":
        os.environ[RELAUNCH_FLAG] = "1"
        os.execv(str(EXPECTED_PYTHON), [str(EXPECTED_PYTHON), str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])

    tkinter_report = check_tkinter() if gui else None
    if not report["valid"] or (tkinter_report is not None and not tkinter_report["available"]):
        _print_failure(report, tkinter_report=tkinter_report)
        raise SystemExit(1)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--generate-requirements", action="store_true")
    args = parser.parse_args()
    if args.generate_requirements:
        print(generate_requirements())
    else:
        print(json.dumps(check_environment(), ensure_ascii=False, indent=4))
