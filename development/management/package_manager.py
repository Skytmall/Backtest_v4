"""
Package Manager

負責外部函式庫的版本、授權、依賴與環境管理。

不負責：
    1. 市場資料處理。
    2. 正式回測運算。
    3. 原始碼依賴掃描。
    4. 未經確認的套件更新。
"""

from __future__ import annotations

import json
import re
import sys
import platform
import subprocess

from pathlib import Path
from datetime import datetime, timezone
from importlib import metadata
from typing import Any


VERSION = "1.1.0"

ROOT = Path(__file__).resolve().parents[2]

TEST_ENV_DIR = ROOT / ".package_test_envs"

METADATA_DIR = (
    ROOT / "development" / "management" / "metadata"
)

EXTERNAL_REPORT = (
    METADATA_DIR / "external_dependencies.json"
)

BACKUP_DIR = METADATA_DIR / "package_snapshots"

PIP_TIMEOUT = 120


# ==================================================
# 底層工具
# ==================================================

def _normalize_name(name: str) -> str:
    """標準化套件名稱。"""

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Invalid package name.")

    return re.sub(
        r"[-_.]+",
        "-",
        name.strip()
    ).lower()


def _utc_now() -> str:

    return datetime.now(timezone.utc).isoformat()


def _run_pip(
    arguments: list[str],
    timeout: int = PIP_TIMEOUT,
) -> dict[str, Any]:
    """使用目前 Python 環境執行 pip。"""

    command = [
        sys.executable,
        "-m",
        "pip",
        "--disable-pip-version-check",
        *arguments,
    ]

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )

    return {
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def _require_success(result: dict) -> None:

    if result["returncode"] != 0:

        raise RuntimeError(
            result["stderr"]
            or result["stdout"]
            or "pip command failed."
        )


# ==================================================
# Python 環境資訊
# ==================================================

def get_environment_info() -> dict[str, Any]:
    """
    取得目前 Python 執行環境。

    @debug
    """

    return {
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "virtual_environment": (
            sys.prefix != sys.base_prefix
        ),
        "environment_path": sys.prefix,
    }


# ==================================================
# 已安裝套件
# ==================================================

def list_packages() -> list[dict[str, Any]]:
    """
    列出目前環境已安裝的外部套件。

    @debug
    """

    packages = []

    for distribution in metadata.distributions():

        name = distribution.metadata.get("Name")

        if not name:
            continue

        packages.append({
            "name": name,
            "version": distribution.version,
        })

    return sorted(
        packages,
        key=lambda item: _normalize_name(
            item["name"]
        ),
    )


def get_package_info(
    package_name: str,
) -> dict[str, Any]:
    """
    取得指定套件的版本、授權及依賴資訊。

    @debug
    """

    _normalize_name(package_name)

    distribution = metadata.distribution(
        package_name
    )

    information = distribution.metadata

    return {
        "name": information.get("Name"),
        "version": distribution.version,
        "summary": information.get("Summary"),
        "author": information.get("Author"),
        "homepage": information.get("Home-page"),
        "license": information.get("License"),
        "license_expression": information.get(
            "License-Expression"
        ),
        "license_classifiers": [
            item
            for item in information.get_all(
                "Classifier", []
            )
            if item.startswith("License ::")
        ],
        "requires_python": information.get(
            "Requires-Python"
        ),
        "requires": distribution.requires or [],
        "installation_path": str(
            distribution.locate_file("")
        ),
    }


# ==================================================
# 必要套件檢查
# ==================================================

def check_packages(
    packages: list[str],
) -> dict[str, Any]:
    """
    檢查指定套件是否已安裝。

    @debug
    """

    if not isinstance(packages, list):
        raise TypeError("Packages must be a list.")

    installed = {}
    missing = []

    for name in packages:

        _normalize_name(name)

        try:

            installed[name] = metadata.version(name)

        except metadata.PackageNotFoundError:

            missing.append(name)

    return {
        "status": "pass" if not missing else "fail",
        "installed": installed,
        "missing": missing,
    }


# ==================================================
# 依賴衝突檢查
# ==================================================

def check_conflicts() -> dict[str, Any]:
    """
    使用 pip check 檢查套件依賴。

    @debug
    """

    result = _run_pip(["check"])

    return {
        "status": (
            "pass"
            if result["returncode"] == 0
            else "fail"
        ),
        **result,
    }


# ==================================================
# 套件更新檢查
# ==================================================

def check_updates() -> dict[str, Any]:
    """
    查詢存在新版本的套件。

    此功能需要網路連線，但不會安裝或更新套件。

    @debug
    """

    result = _run_pip([
        "list",
        "--outdated",
        "--format=json",
    ])

    _require_success(result)

    packages = json.loads(result["stdout"])

    return {
        "checked_at": _utc_now(),
        "update_count": len(packages),
        "packages": packages,
        "stderr": result["stderr"],
    }


# ==================================================
# 外部依賴報告
# ==================================================

def _load_external_report() -> dict[str, Any]:

    if not EXTERNAL_REPORT.is_file():

        raise FileNotFoundError(
            "External dependency report not found. "
            "Run Dependency Manager first."
        )

    report = json.loads(
        EXTERNAL_REPORT.read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(report.get("packages"), dict):

        raise ValueError(
            "Invalid external dependency report."
        )

    return report


# ==================================================
# 套件更新影響範圍
# ==================================================

def analyze_update_impact(
    package_name: str,
) -> dict[str, Any]:
    """
    查詢更新指定套件可能直接影響的檔案及 API。

    @debug
    """

    target = _normalize_name(package_name)

    report = _load_external_report()

    matched = []
    files = set()
    calls = []
    imports = []

    for name, information in report["packages"].items():

        distributions = information.get(
            "distributions", {}
        )

        candidates = {
            _normalize_name(name),
            *(
                _normalize_name(item)
                for item in distributions
            ),
        }

        if target not in candidates:
            continue

        matched.append(name)

        files.update(
            information.get("files", [])
        )

        calls.extend(
            information.get("calls", [])
        )

        imports.extend(
            information.get("imports", [])
        )

    try:

        installed_version = metadata.version(
            package_name
        )

    except metadata.PackageNotFoundError:

        installed_version = None

    return {
        "package": package_name,
        "installed_version": installed_version,
        "report_generated_at": report.get(
            "generated_at"
        ),
        "status": (
            "matched"
            if matched
            else "no_static_match"
        ),
        "matched_import_names": sorted(matched),
        "file_count": len(files),
        "import_count": len(imports),
        "call_count": len(calls),
        "files": sorted(files),
        "imports": imports,
        "calls": calls,
        "scan_errors": report.get("errors", []),
        "analysis_type": "direct_static_dependencies",
        "limitations": [
            "不包含完整間接依賴",
            "不保證辨識所有動態呼叫",
            "不保證依賴報告為最新版本",
            "不直接判斷新版 API 是否相容",
        ],
    }


# ==================================================
# 套件環境備份
# ==================================================

def backup_requirements() -> dict[str, Any]:
    """
    備份目前套件版本及 Python 環境資訊。

    不修改目前已安裝的套件。

    @debug
    """

    result = _run_pip([
        "freeze",
        "--all",
    ])

    _require_success(result)

    timestamp = datetime.now(timezone.utc)

    snapshot_id = timestamp.strftime(
        "%Y%m%dT%H%M%S_%fZ"
    )

    snapshot = BACKUP_DIR / snapshot_id

    snapshot.mkdir(
        parents=True,
        exist_ok=False,
    )

    requirements_path = (
        snapshot / "requirements.txt"
    )

    environment_path = (
        snapshot / "environment.json"
    )

    requirements_path.write_text(
        result["stdout"] + "\n",
        encoding="utf-8",
    )

    environment = {
        "created_at": timestamp.isoformat(),
        "environment": get_environment_info(),
        "packages": list_packages(),
    }

    environment_path.write_text(
        json.dumps(
            environment,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return {
        "status": "saved",
        "snapshot_id": snapshot_id,
        "package_count": len(
            environment["packages"]
        ),
        "snapshot_path": str(snapshot),
        "requirements": str(requirements_path),
        "environment": str(environment_path),
    }


# ==================================================
# 獨立套件測試環境
# ==================================================

def _get_test_environment_path(
    environment_name: str,
) -> Path:

    if not isinstance(environment_name, str):
        raise TypeError("Invalid environment name.")

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
        environment_name,
    ):
        raise ValueError("Invalid environment name.")

    root = TEST_ENV_DIR.resolve()

    path = (root / environment_name).resolve()

    if path.parent != root:
        raise ValueError("Invalid environment path.")

    if path == Path(sys.prefix).resolve():
        raise ValueError("Active environment is protected.")

    return path


def _get_test_python(
    environment_name: str,
) -> Path:

    path = _get_test_environment_path(
        environment_name
    )

    python = (
        path / "Scripts" / "python.exe"
        if sys.platform == "win32"
        else path / "bin" / "python"
    )

    if not (path / "pyvenv.cfg").is_file():
        raise ValueError("Invalid virtual environment.")

    if not python.is_file():
        raise FileNotFoundError(python)

    return python


def _run_environment_command(
    command: list[str],
    timeout: int = 900,
) -> dict[str, Any]:

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )

    return {
        "status": (
            "pass" if result.returncode == 0
            else "fail"
        ),
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def create_test_environment(
    environment_name: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """
    建立獨立套件測試環境。

    @debug
    """

    if confirm is not True:
        raise PermissionError("Confirmation required.")

    path = _get_test_environment_path(
        environment_name
    )

    if path.exists():
        raise FileExistsError(path)

    TEST_ENV_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    result = _run_environment_command([
        sys.executable,
        "-m",
        "venv",
        str(path),
    ])

    return {
        **result,
        "environment_name": environment_name,
        "environment_path": str(path),
    }


# ==================================================
# 測試環境套件安裝
# ==================================================

def install_packages(
    environment_name: str,
    packages: list[str],
    confirm: bool = False,
) -> dict[str, Any]:
    """
    在指定測試環境安裝固定版本套件。

    @debug
    """

    if confirm is not True:
        raise PermissionError("Confirmation required.")

    if not isinstance(packages, list) or not packages:
        raise ValueError("Packages must be a non-empty list.")

    for package in packages:

        if not isinstance(package, str):
            raise TypeError("Invalid package specification.")

        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]*"
            r"==[A-Za-z0-9][A-Za-z0-9.!+_-]*",
            package,
        ):
            raise ValueError(
                "Package must specify an exact version."
            )

    python = _get_test_python(environment_name)

    result = _run_environment_command([
        str(python),
        "-m",
        "pip",
        "--disable-pip-version-check",
        "install",
        *packages,
    ])

    return {
        **result,
        "environment_name": environment_name,
        "packages": packages,
    }


def check_environment(
    environment_name: str,
) -> dict[str, Any]:
    """
    檢查指定測試環境的套件依賴衝突。

    @debug
    """

    python = _get_test_python(environment_name)

    return _run_environment_command([
        str(python),
        "-m",
        "pip",
        "--disable-pip-version-check",
        "check",
    ])


# ==================================================
# 依據版本備份重建環境
# ==================================================

def restore_environment(
    snapshot_id: str,
    environment_name: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """
    依據版本備份建立新的獨立環境。

    不覆蓋現有虛擬環境。

    @debug
    """

    if confirm is not True:
        raise PermissionError("Confirmation required.")

    if not isinstance(snapshot_id, str):
        raise TypeError("Invalid snapshot ID.")

    if not re.fullmatch(
        r"\d{8}T\d{6}_\d{6}Z",
        snapshot_id,
    ):
        raise ValueError("Invalid snapshot ID.")

    requirements = (
        BACKUP_DIR / snapshot_id / "requirements.txt"
    )

    if not requirements.is_file():
        raise FileNotFoundError(requirements)

    creation = create_test_environment(
        environment_name=environment_name,
        confirm=True,
    )

    if creation["status"] != "pass":
        return {
            "status": "fail",
            "stage": "creation",
            "creation": creation,
        }

    python = _get_test_python(environment_name)

    installation = _run_environment_command([
        str(python),
        "-m",
        "pip",
        "--disable-pip-version-check",
        "install",
        "-r",
        str(requirements),
    ])

    if installation["status"] != "pass":
        return {
            "status": "fail",
            "stage": "installation",
            "creation": creation,
            "installation": installation,
        }

    validation = check_environment(
        environment_name
    )

    return {
        "status": (
            "restored"
            if validation["status"] == "pass"
            else "fail"
        ),
        "snapshot_id": snapshot_id,
        "environment_name": environment_name,
        "creation": creation,
        "installation": installation,
        "validation": validation,
    }


# ==================================================
# 模組資訊
# ==================================================

def get_package_manager_info() -> dict[str, Any]:
    """
    取得 Package Manager 功能資訊。

    @debug
    """

    return {
        "module": "package_manager",
        "version": VERSION,
        "supported_features": [
            "environment_detection",
            "installed_package_listing",
            "package_metadata",
            "license_metadata",
            "package_availability_check",
            "dependency_conflict_check",
            "update_check",
            "static_update_impact_analysis",
            "environment_snapshot",
            "isolated_test_environment",
            "confirmed_package_installation",
            "exact_version_installation",
            "test_environment_validation",
            "snapshot_based_environment_reconstruction",
        ],
        "limitations": [
            "不自動安裝或更新套件",
            "僅支援重建獨立環境，不覆蓋正式環境",
            "環境重建依賴套件來源及版本可取得性",
            "尚未自動執行 API 相容性與回歸測試",
            "環境重建失敗時保留現場供除錯",
            "尚未支援間接依賴影響分析",
            "授權資訊僅依據套件中繼資料",
            "版本清單不等同完整環境備份",
        ],
    }
