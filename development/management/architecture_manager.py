"""
Architecture Manager

根據 dependencies.json 自動生成 ARCHITECTURE.md。

本模組僅負責架構文件生成，
不負責依賴掃描，也不修改正式功能模組。
"""

from __future__ import annotations

import argparse
import json

from pathlib import Path
from typing import Any


ARCHITECTURE_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[2]


def _refresh_dependencies() -> Path:
    """Run Dependency Manager and return its actual report path."""

    import importlib
    import sys

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    dependency_manager = importlib.import_module(
        "development.management.dependency_manager"
    )

    dependency_manager.main()

    dependency_file = Path(dependency_manager.OUTPUT)

    if not dependency_file.is_file():
        raise FileNotFoundError(
            f"Dependency Manager did not create: {dependency_file}"
        )

    return dependency_file


def load_dependencies(
    filename: str | Path,
) -> dict[str, Any]:
    """讀取依賴分析結果。"""

    path = Path(filename)

    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Invalid dependency data.")

    if not isinstance(data.get("modules"), dict):
        raise ValueError("Missing or invalid modules.")

    return data


def _format_list(values: list) -> str:
    """將清單轉換為 Markdown 文字。"""

    if not values:
        return "無"

    return "、".join(
        f"`{value}`" for value in values
    )


def _build_overview(data: dict) -> list[str]:
    """建立系統架構摘要。"""

    return [
        "## 1. 系統概況",
        "",
        f"- 架構管理器版本：{ARCHITECTURE_VERSION}",
        f"- 依賴分析版本：{data.get('version', 'unknown')}",
        f"- 掃描時間：{data.get('generated_at', 'unknown')}",
        f"- 模組數量：{data.get('module_count', 0)}",
        f"- 函式數量：{data.get('function_count', 0)}",
        "",
    ]


def _build_structure(modules: dict) -> list[str]:
    """建立專案模組路徑清單。"""

    lines = [
        "## 2. 專案結構",
        "",
        "```text",
    ]

    tree: dict[str, dict] = {}

    for name, module in modules.items():
        path = str(module.get("path", name)).replace("\\", "/")
        parts = [part for part in path.split("/") if part]

        branch = tree

        for part in parts:
            branch = branch.setdefault(part, {})

    def render(
        branch: dict[str, dict],
        prefix: str = "",
    ) -> None:
        entries = sorted(branch.items())

        for index, (name, children) in enumerate(entries):
            is_last = index == len(entries) - 1
            connector = "`-- " if is_last else "|-- "

            lines.append(prefix + connector + name)

            if children:
                child_prefix = prefix + ("    " if is_last else "|   ")
                render(children, child_prefix)

    render(tree)

    lines.extend(["```", ""])

    return lines


def _build_modules(modules: dict) -> list[str]:
    """建立各模組的職責及介面說明。"""

    lines = [
        "## 3. 模組說明",
        "",
    ]

    for name, module in sorted(modules.items()):

        description = (
            module.get("description")
            or "尚未提供模組說明"
        )

        lines.extend([
            f"### {name}",
            "",
            description,
            "",
            f"- 路徑：`{module.get('path', name)}`",
            "- 公開函式：" + _format_list(
                module.get("public_functions", [])
            ),
            "- 類別：" + _format_list(
                module.get("classes", [])
            ),
            "- 依賴模組：" + _format_list(
                module.get("internal_dependencies", [])
            ),
            "- 被依賴模組：" + _format_list(
                module.get("required_by", [])
            ),
            "- 外部套件：" + _format_list(
                module.get("external_dependencies", [])
            ),
            "",
        ])

        functions = module.get("functions", {})

        for function in functions.values():

            if function.get("visibility") != "public":
                continue

            function_name = function.get("name", "")
            description = (
                function.get("description")
                or "尚未提供函式說明"
            )

            lines.extend([
                f"#### `{function_name}`",
                "",
                description,
                "",
            ])

    return lines


def _build_dependencies(modules: dict) -> list[str]:
    """建立模組依賴方向。"""

    lines = [
        "## 4. 模組依賴方向",
        "",
        "A → B 表示 A 依賴 B。",
        "",
        "```text",
    ]

    for name, module in sorted(modules.items()):

        for dependency in sorted(
            module.get("internal_dependencies", [])
        ):
            lines.append(
                f"{name} -> {dependency}"
            )

    lines.extend(["```", ""])

    return lines


def _build_external_dependencies(
    modules: dict,
) -> list[str]:
    """彙整外部套件依賴。"""

    dependencies = set()

    for module in modules.values():
        dependencies.update(
            module.get("external_dependencies", [])
        )

    lines = [
        "## 5. 外部套件",
        "",
    ]

    for dependency in sorted(dependencies):
        lines.append(f"- `{dependency}`")

    if not dependencies:
        lines.append("無")

    lines.append("")

    return lines


def _build_diagnostics(data: dict) -> list[str]:
    """建立架構診斷資訊。"""

    circular = data.get("circular_dependencies", [])
    errors = data.get("scan_errors", [])

    lines = [
        "## 6. 架構診斷",
        "",
        f"- 循環依賴數量：{len(circular)}",
        f"- 掃描錯誤數量：{len(errors)}",
        "",
    ]

    if circular:
        lines.append("### 循環依賴")
        lines.append("")

        for item in circular:
            lines.append(f"- {item}")

        lines.append("")

    if errors:
        lines.append("### 掃描錯誤")
        lines.append("")

        for error in errors:
            lines.append(f"- {error}")

        lines.append("")

    lines.extend([
        "### 分析限制",
        "",
        "本文件依據靜態依賴分析結果生成。",
        "不保證完整涵蓋動態匯入、執行期依賴及資料流向。",
        "架構設計原則另由 RULES.md 定義。",
        "",
    ])

    return lines


def generate_architecture(
    dependency_file: str | Path | None = None,
    output_file: str | Path = ROOT / "ARCHITECTURE.md",
) -> dict[str, Any]:
    """生成系統架構文件。"""

    refreshed_dependency_file = _refresh_dependencies()

    data = load_dependencies(
        dependency_file
        if dependency_file is not None
        else refreshed_dependency_file
    )
    modules = data["modules"]

    lines = [
        "# System Architecture",
        "",
        "> 本文件由 Architecture Manager 自動生成。",
        "> 請勿直接修改本文件。",
        "",
    ]

    lines.extend(_build_overview(data))
    lines.extend(_build_structure(modules))
    lines.extend(_build_modules(modules))
    lines.extend(_build_dependencies(modules))
    lines.extend(_build_external_dependencies(modules))
    lines.extend(_build_diagnostics(data))

    output_path = Path(output_file)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    return {
        "status": "generated",
        "version": ARCHITECTURE_VERSION,
        "output": str(output_path.resolve()),
        "module_count": len(modules),
        "function_count": data.get("function_count", 0),
    }


def main() -> None:
    """Architecture Manager 命令列入口。"""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "dependency_file",
        type=Path,
        nargs="?",
        default=None,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "ARCHITECTURE.md",
    )

    args = parser.parse_args()

    result = generate_architecture(
        dependency_file=args.dependency_file,
        output_file=args.output,
    )

    print(json.dumps(
        result,
        indent=4,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
