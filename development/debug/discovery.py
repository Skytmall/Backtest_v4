import inspect
import importlib
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

EXCLUDED_DIRECTORIES = {
    "archive",
    "workspace",
    ".venv",
    "venv",
    ".package_test_envs",
    "site-packages",
    ".git",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "build",
    "dist",
    "data",
    "logs",
    "metadata",
    "tests",
}


def discover_functions():

    functions = {}

    for path in sorted(ROOT.rglob("*.py")):

        if EXCLUDED_DIRECTORIES.intersection(
            path.relative_to(ROOT).parts
        ):
            continue

        try:
            tree = ast.parse(
                path.read_text(encoding="utf-8-sig")
            )

            names = [
                node.name
                for node in tree.body
                if isinstance(node, ast.FunctionDef)
                and not node.name.startswith("_")
                and "@debug" in (ast.get_docstring(node) or "").splitlines()
            ]

            if not names:
                continue

            module_name = ".".join(
                path.relative_to(ROOT).with_suffix("").parts
            )

            module = importlib.import_module(module_name)

            for name in names:

                function = getattr(module, name)

                if inspect.isfunction(function):
                    functions[f"{module_name}.{name}"] = function

        except Exception as error:
            print(f"掃描失敗：{path.name}：{error}")

    return functions
