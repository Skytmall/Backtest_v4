
import ast
import json
import sys

from development.management.external_dependency_scanner import (
    scan_external_dependencies,
)
from pathlib import Path
from datetime import datetime, timezone


# ========================================
# 基本設定
# ========================================

VERSION = "1.3.1"

ROOT = Path(__file__).resolve().parents[2]

OUTPUT = ROOT / "development" / "management" / "metadata" / "dependencies.json"

EXTERNAL_OUTPUT = OUTPUT.parent / "external_dependencies.json"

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


# ========================================
# 檔案掃描
# ========================================

def scan_files():

    return sorted(
        path for path in ROOT.rglob("*.py")
        if not EXCLUDED.intersection(
            path.relative_to(ROOT).parts
        )
    )


def module_name(path):

    parts = list(
        path.relative_to(ROOT).with_suffix("").parts
    )

    if parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


# ========================================
# AST 資料轉換
# ========================================

def expression(node):

    if node is None:
        return None

    return ast.unparse(node)


# ========================================
# 函式參數分析
# ========================================

def analyze_parameters(node):

    parameters = []
    args = node.args

    positional = args.posonlyargs + args.args

    defaults = (
        [None] * (len(positional) - len(args.defaults))
        + list(args.defaults)
    )

    def add_parameter(arg, default=None,
                      kind="positional", required=True):

        parameters.append({
            "name": arg.arg,
            "type": expression(arg.annotation),
            "kind": kind,
            "default": expression(default),
            "required": required
        })

    for index, (arg, default) in enumerate(
        zip(positional, defaults)
    ):

        kind = (
            "positional_only"
            if index < len(args.posonlyargs)
            else "positional_or_keyword"
        )

        add_parameter(
            arg,
            default,
            kind,
            required=default is None
        )

    if args.vararg:
        add_parameter(
            args.vararg,
            kind="var_positional",
            required=False
        )

    for arg, default in zip(
        args.kwonlyargs, args.kw_defaults
    ):

        add_parameter(
            arg,
            default,
            kind="keyword_only",
            required=default is None
        )

    if args.kwarg:
        add_parameter(
            args.kwarg,
            kind="var_keyword",
            required=False
        )

    return parameters


# ========================================
# 函式呼叫分析
# ========================================

class CallVisitor(ast.NodeVisitor):

    def __init__(self):
        self.calls = set()

    def visit_Call(self, node):

        self.calls.add(expression(node.func))
        self.generic_visit(node)

    # 避免將巢狀函式的呼叫歸入外層函式

    def visit_FunctionDef(self, node):
        pass

    def visit_AsyncFunctionDef(self, node):
        pass

    def visit_ClassDef(self, node):
        pass

    def visit_Lambda(self, node):
        pass


def analyze_calls(node):

    visitor = CallVisitor()

    for statement in node.body:
        visitor.visit(statement)

    return sorted(visitor.calls)


# ========================================
# 函式詳細資訊
# ========================================

def analyze_function(node, module, class_name=None):

    docstring = ast.get_docstring(node) or ""

    qualified_name = (
        f"{module}.{class_name}.{node.name}"
        if class_name
        else f"{module}.{node.name}"
    )

    description = "\n".join(
        line for line in docstring.splitlines()
        if line.strip() != "@debug"
    ).strip()

    return {
        "name": node.name,
        "qualified_name": qualified_name,
        "module": module,
        "class": class_name,
        "description": description,
        "visibility": (
            "private" if node.name.startswith("_")
            else "public"
        ),
        "parameters": analyze_parameters(node),
        "return_type": expression(node.returns),
        "line_start": node.lineno,
        "line_end": node.end_lineno,
        "debuggable": "@debug" in docstring.splitlines(),
        "async": isinstance(node, ast.AsyncFunctionDef),
        "calls": analyze_calls(node),
        "resolved_calls": [],
        "unresolved_calls": [],
        "called_by": []
    }


# ========================================
# 匯入關係分析
# ========================================

def analyze_imports(tree):

    imports = set()
    aliases = {}

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):

            for item in node.names:

                imports.add(item.name)

                alias = item.asname or item.name.split(".")[0]

                aliases[alias] = (
                    item.name if item.asname
                    else item.name.split(".")[0]
                )

        elif isinstance(node, ast.ImportFrom):

            prefix = "." * node.level + (node.module or "")

            for item in node.names:

                separator = (
                    "" if prefix.endswith(".") else "."
                )

                full_name = prefix + separator + item.name

                imports.add(full_name)

                aliases[item.asname or item.name] = full_name

    return sorted(imports), aliases


# ========================================
# 模組分析
# ========================================

def analyze_file(path):

    module = module_name(path)

    tree = ast.parse(
        path.read_text(encoding="utf-8-sig")
    )

    imports, aliases = analyze_imports(tree)

    result = {
        "path": path.relative_to(ROOT).as_posix(),
        "description": ast.get_docstring(tree) or "",
        "public_functions": [],
        "private_functions": [],
        "classes": [],
        "functions": {},
        "imports": imports,
        "import_aliases": aliases
    }

    for node in tree.body:

        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef)
        ):

            function = analyze_function(node, module)

            result["functions"][
                function["qualified_name"]
            ] = function

            if node.name.startswith("_"):
                result["private_functions"].append(node.name)
            else:
                result["public_functions"].append(node.name)

        elif isinstance(node, ast.ClassDef):

            result["classes"].append(node.name)

            for method in node.body:

                if isinstance(
                    method,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                ):

                    function = analyze_function(
                        method, module, node.name
                    )

                    result["functions"][
                        function["qualified_name"]
                    ] = function

    return result


# ========================================
# 相對匯入解析
# ========================================

def resolve_import(imported, name, module):

    if not imported.startswith("."):
        return imported

    level = len(imported) - len(imported.lstrip("."))

    package = (
        name.split(".")
        if module["path"].endswith("__init__.py")
        else name.split(".")[:-1]
    )

    if level > len(package):
        return None

    prefix = package[:len(package) - level + 1]

    return ".".join(
        prefix + [imported.lstrip(".")]
    )


# ========================================
# 模組依賴分析
# ========================================

def analyze_dependencies(modules):

    for name, module in modules.items():

        internal = set()
        external = set()
        standard = set()
        unresolved = set()

        for original in module["imports"]:

            imported = resolve_import(
                original, name, module
            )

            if imported is None:
                unresolved.add(original)
                continue

            candidate = imported

            while candidate and candidate not in modules:
                candidate = candidate.rpartition(".")[0]

            if candidate in modules:

                if candidate != name:
                    internal.add(candidate)

            else:

                top = imported.split(".")[0]

                if top in sys.stdlib_module_names:
                    standard.add(top)
                else:
                    external.add(top)

        module["internal_dependencies"] = sorted(internal)
        module["external_dependencies"] = sorted(external)
        module["standard_dependencies"] = sorted(standard)
        module["unresolved_imports"] = sorted(unresolved)
        module["required_by"] = []

    for name, module in modules.items():

        for dependency in module["internal_dependencies"]:

            modules[dependency]["required_by"].append(name)


# ========================================
# 跨庫函式呼叫解析
# ========================================

def analyze_function_dependencies(modules):

    all_functions = {}

    for module in modules.values():
        all_functions.update(module["functions"])

    for module_name, module in modules.items():

        aliases = module["import_aliases"]

        for name, function in module["functions"].items():

            resolved = set()
            unresolved = set()

            for call in function["calls"]:

                parts = call.split(".")
                candidates = []

                # 支援 self.method() 與 cls.method()

                if (
                    parts[0] in ("self", "cls")
                    and function["class"]
                ):

                    candidates.append(
                        module_name + "."
                        + function["class"] + "."
                        + ".".join(parts[1:])
                    )

                # 匯入函式及模組別名

                elif parts[0] in aliases:

                    target = resolve_import(
                        aliases[parts[0]],
                        module_name,
                        module
                    )

                    if target:

                        candidates.append(
                            ".".join([target] + parts[1:])
                        )

                else:

                    candidates.append(
                        f"{module_name}.{call}"
                    )

                    candidates.append(call)

                target = next(
                    (
                        candidate for candidate in candidates
                        if candidate in all_functions
                    ),
                    None
                )

                if target:
                    resolved.add(target)
                else:
                    unresolved.add(call)

            function["resolved_calls"] = sorted(resolved)
            function["unresolved_calls"] = sorted(unresolved)

            for target in resolved:

                all_functions[target]["called_by"].append(name)

    for function in all_functions.values():

        function["called_by"] = sorted(
            set(function["called_by"])
        )

    return all_functions


# ========================================
# 循環依賴偵測
# ========================================

def detect_cycles(modules):

    visited = set()
    active = []
    cycles = []

    def visit(name):

        if name in active:

            index = active.index(name)
            cycle = active[index:] + [name]

            if cycle not in cycles:
                cycles.append(cycle)

            return

        if name in visited:
            return

        active.append(name)

        for dependency in modules[name]["internal_dependencies"]:
            visit(dependency)

        active.pop()
        visited.add(name)

    for name in modules:
        visit(name)

    return cycles


# ========================================
# JSON 輸出
# ========================================

def export_report(modules, functions, errors):

    report = {
        "version": VERSION,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "module_count": len(modules),
        "function_count": len(functions),
        "circular_dependencies": detect_cycles(modules),
        "scan_errors": errors,
        "modules": modules
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    return report


# ========================================
# 主程式
# ========================================

def export_external_report():

    report = scan_external_dependencies(
        project_root=str(ROOT)
    )

    report["generated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    EXTERNAL_OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    EXTERNAL_OUTPUT.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    return report


def main():

    modules = {}
    errors = []

    for path in scan_files():

        try:

            modules[module_name(path)] = analyze_file(path)

        except Exception as error:

            errors.append({
                "path": str(path),
                "error": str(error)
            })

    analyze_dependencies(modules)

    functions = analyze_function_dependencies(modules)

    report = export_report(
        modules, functions, errors
    )

    external_report = export_external_report()

    print(f"Dependency Manager V{VERSION}")
    print("依賴關係掃描完成")
    print(f"模組數量：{len(modules)}")
    print(f"函式數量：{len(functions)}")
    print(f"循環依賴：{len(report['circular_dependencies'])}")
    print(f"掃描錯誤：{len(errors)}")
    print(f"輸出位置：{OUTPUT}")

    print(
        f"外部函式庫："
        f"{external_report['package_count']}"
    )

    print(
        f"外部 API 呼叫："
        f"{external_report['call_count']}"
    )

    print(
        f"動態載入紀錄："
        f"{len(external_report['dynamic_imports'])}"
    )

    print(
        f"外部依賴掃描錯誤："
        f"{len(external_report['errors'])}"
    )

    print(f"外部依賴輸出位置：{EXTERNAL_OUTPUT}")


if __name__ == "__main__":
    main()
