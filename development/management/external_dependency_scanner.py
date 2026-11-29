"""
External Dependency Scanner

利用 AST 掃描專案的外部函式庫依賴。

不執行被掃描的程式碼。
不安裝或更新外部函式庫。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from importlib import metadata
from typing import Any


SCANNER_VERSION = "1.0.1"

EXCLUDED = {
    "archive",
    "backups",
    "patch_backups",
    ".venv",
    "venv",
    ".git",
    "__pycache__",
    "site-packages",
    ".package_test_envs",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "build",
    "dist",
}


class ExternalDependencyVisitor(ast.NodeVisitor):

    def __init__(
        self,
        filename: str,
        local_modules: set[str],
        distributions: dict,
    ) -> None:

        self.filename = filename
        self.local_modules = local_modules
        self.distributions = distributions

        self.bindings = {}
        self.imports = []
        self.calls = []
        self.dynamic_imports = []

    # ==============================================
    # 函式庫分類
    # ==============================================

    def classify(self, path: str) -> str:

        root = path.split(".")[0]

        if root in self.local_modules:
            return "internal"

        if root in sys.stdlib_module_names:
            return "stdlib"

        if root in self.distributions:
            return "external"

        return "unresolved"

    def record_import(
        self,
        path: str,
        alias: str,
        lineno: int,
    ) -> None:

        category = self.classify(path)

        if category in ("external", "unresolved"):

            self.imports.append({
                "package": path.split(".")[0],
                "import_path": path,
                "alias": alias,
                "file": self.filename,
                "line": lineno,
                "category": category,
            })

    # ==============================================
    # Import 追蹤
    # ==============================================

    def visit_Import(self, node: ast.Import) -> None:

        for item in node.names:

            alias = item.asname or item.name.split(".")[0]
            path = item.name if item.asname else alias

            self.bindings[alias] = (path, "direct")

            self.record_import(
                item.name,
                alias,
                node.lineno,
            )

    def visit_ImportFrom(
        self,
        node: ast.ImportFrom,
    ) -> None:

        if node.level or not node.module:
            return

        for item in node.names:

            alias = item.asname or item.name
            path = f"{node.module}.{item.name}"

            if item.name != "*":
                self.bindings[alias] = (path, "direct")

            self.record_import(
                path,
                alias,
                node.lineno,
            )

    # ==============================================
    # 名稱及物件來源解析
    # ==============================================

    def resolve(self, node):

        if isinstance(node, ast.Name):
            return self.bindings.get(node.id)

        if isinstance(node, ast.Attribute):

            parent = self.resolve(node.value)

            if parent is not None:

                path, confidence = parent

                return (
                    f"{path}.{node.attr}",
                    confidence,
                )

        if isinstance(node, ast.Call):

            target = self.resolve(node.func)

            if target is not None:

                return (
                    f"{target[0]}()",
                    "inferred",
                )

        return None

    def bind_target(self, target, origin) -> None:

        if isinstance(target, ast.Name):

            if origin is None:
                self.bindings.pop(target.id, None)
            else:
                self.bindings[target.id] = origin

        elif isinstance(target, (ast.Tuple, ast.List)):

            for item in target.elts:
                self.bind_target(item, None)

    def visit_Assign(self, node: ast.Assign) -> None:

        self.visit(node.value)

        origin = self.resolve(node.value)

        for target in node.targets:
            self.bind_target(target, origin)

    def visit_AnnAssign(
        self,
        node: ast.AnnAssign,
    ) -> None:

        if node.value is not None:

            self.visit(node.value)

            self.bind_target(
                node.target,
                self.resolve(node.value),
            )

    # ==============================================
    # 函式作用域
    # ==============================================

    def visit_FunctionDef(
        self,
        node: ast.FunctionDef,
    ) -> None:

        previous = self.bindings

        self.bindings = previous.copy()

        arguments = (
            node.args.posonlyargs
            + node.args.args
            + node.args.kwonlyargs
        )

        for argument in arguments:
            self.bindings.pop(argument.arg, None)

        for argument in (
            node.args.vararg,
            node.args.kwarg,
        ):

            if argument is not None:
                self.bindings.pop(argument.arg, None)

        try:

            for statement in node.body:
                self.visit(statement)

        finally:
            self.bindings = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    # ==============================================
    # 外部函式呼叫追蹤
    # ==============================================

    def visit_Call(self, node: ast.Call) -> None:

        resolved = self.resolve(node.func)

        if resolved is not None:

            path, confidence = resolved
            category = self.classify(path)

            if category in ("external", "unresolved"):

                self.calls.append({
                    "package": path.split(".")[0],
                    "api": path,
                    "file": self.filename,
                    "line": node.lineno,
                    "column": node.col_offset,
                    "category": category,
                    "confidence": confidence,
                })

        else:
            path = ""

        # 動態載入追蹤
        if (
            path == "importlib.import_module"
            or (
                isinstance(node.func, ast.Name)
                and node.func.id == "__import__"
            )
        ):

            target = None

            if (
                node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                target = node.args[0].value

            self.dynamic_imports.append({
                "target": target,
                "file": self.filename,
                "line": node.lineno,
                "resolved": target is not None,
            })

        self.generic_visit(node)


# ==================================================
# 專案掃描
# ==================================================

def scan_external_dependencies(
    project_root: str = ".",
) -> dict[str, Any]:
    """
    掃描專案外部函式庫依賴。

    @debug
    """

    root = Path(project_root).resolve()

    if not root.is_dir():
        raise NotADirectoryError(root)

    distributions = metadata.packages_distributions()

    local_modules = {
        path.name
        for path in root.iterdir()
        if path.is_dir()
        and not path.name.startswith(".")
    }

    local_modules.update(
        path.stem for path in root.glob("*.py")
    )

    files = set(root.glob("*.py"))

    for directory in ("backend", "frontend", "development", "launchers", "benchmarks"):

        path = root / directory

        if path.is_dir():
            files.update(path.rglob("*.py"))

    files = {
        path for path in files
        if not EXCLUDED.intersection(
            path.relative_to(root).parts
        )
    }

    imports = []
    calls = []
    dynamic_imports = []
    errors = []

    for path in sorted(files):

        filename = path.relative_to(root).as_posix()

        try:

            source = path.read_text(encoding="utf-8-sig")
            tree = ast.parse(source, filename=filename)

            visitor = ExternalDependencyVisitor(
                filename=filename,
                local_modules=local_modules,
                distributions=distributions,
            )

            visitor.visit(tree)

            imports.extend(visitor.imports)
            calls.extend(visitor.calls)
            dynamic_imports.extend(visitor.dynamic_imports)

        except (SyntaxError, OSError, UnicodeError) as exc:

            errors.append({
                "file": filename,
                "error": str(exc),
            })

    # ==============================================
    # 套件彙整
    # ==============================================

    packages = {}

    for record_type, records in (
        ("imports", imports),
        ("calls", calls),
    ):

        for record in records:

            name = record["package"]

            if name not in packages:

                versions = {}

                for distribution in distributions.get(
                    name, []
                ):

                    try:
                        versions[distribution] = (
                            metadata.version(distribution)
                        )
                    except metadata.PackageNotFoundError:
                        versions[distribution] = None

                packages[name] = {
                    "category": record["category"],
                    "distributions": versions,
                    "files": set(),
                    "imports": [],
                    "calls": [],
                }

            package = packages[name]

            package["files"].add(record["file"])
            package[record_type].append(record)

    for package in packages.values():
        package["files"] = sorted(package["files"])

    return {
        "scanner_version": SCANNER_VERSION,
        "files_scanned": len(files),
        "package_count": len(packages),
        "import_count": len(imports),
        "call_count": len(calls),
        "packages": dict(sorted(packages.items())),
        "dynamic_imports": dynamic_imports,
        "errors": errors,
    }


def get_scanner_info() -> dict[str, Any]:
    """
    取得外部依賴掃描器資訊。

    @debug
    """

    return {
        "module": "external_dependency_scanner",
        "version": SCANNER_VERSION,
        "supported_features": [
            "ast_static_analysis",
            "external_import_tracking",
            "external_api_tracking",
            "import_alias_resolution",
            "basic_object_origin_inference",
            "dynamic_import_detection",
            "package_version_tracking",
            "source_location_tracking",
        ],
        "limitations": [
            "無法完整解析動態呼叫",
            "不保證物件型別推斷正確",
            "不執行完整控制流分析",
            "不驗證外部 API 相容性",
        ],
    }
