"""Shared execution services for the terminal and Tkinter DevTool UIs."""

from __future__ import annotations

import inspect
import json
import time
import traceback
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class ExecutionResult:
    """A serializable summary of one function invocation."""

    function_name: str
    ok: bool
    value: Any = None
    elapsed: float = 0.0
    error: str = ""
    traceback_text: str = ""


def _annotation_name(annotation: Any) -> str:
    if annotation is inspect.Parameter.empty:
        return ""
    if isinstance(annotation, str):
        return annotation
    return getattr(annotation, "__name__", str(annotation))


def convert_value(value: Any, annotation: Any) -> Any:
    """Convert a UI/JSON value using a function parameter annotation."""

    if value is None or not isinstance(value, str):
        return value
    name = _annotation_name(annotation).lower()
    if name in {"str", "string"}:
        return value
    if name == "int":
        return int(value)
    if name == "float":
        return float(value)
    if name == "bool":
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no"}:
            return False
        raise ValueError("Boolean values must be true/false, 1/0, or yes/no")
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def build_arguments(function: Callable[..., Any], values: dict[str, Any], session: dict[str, Any]) -> dict[str, Any]:
    """Validate and convert dynamically supplied function arguments."""

    arguments: dict[str, Any] = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if parameter.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            raise TypeError(f"Unsupported parameter kind for {name}: {parameter.kind}")
        raw_value = values.get(name, "")
        if raw_value == "" and parameter.default is not inspect.Parameter.empty:
            arguments[name] = parameter.default
        elif raw_value == "$last":
            if "last" not in session:
                raise ValueError("$last is not available until a function has completed")
            arguments[name] = session["last"]
        elif raw_value == "" and parameter.default is inspect.Parameter.empty:
            raise ValueError(f"Missing required parameter: {name}")
        else:
            arguments[name] = convert_value(raw_value, parameter.annotation)
    return arguments


def execute_with_arguments(function: Callable[..., Any], values: dict[str, Any], session: dict[str, Any]) -> ExecutionResult:
    """Execute one function without interacting with a UI."""

    started = time.perf_counter()
    function_name = f"{function.__module__}.{function.__qualname__}"
    try:
        arguments = build_arguments(function, values, session)
        result = function(**arguments)
        elapsed = time.perf_counter() - started
        session["last"] = result
        return ExecutionResult(function_name, True, result, elapsed)
    except Exception as error:
        return ExecutionResult(function_name, False, error=str(error), elapsed=time.perf_counter() - started, traceback_text=traceback.format_exc())


def load_commands(filename: str) -> list[dict[str, Any]]:
    """Load a JSON command list."""

    with open(filename, encoding="utf-8") as stream:
        return parse_commands(json.load(stream))


def parse_commands(payload: Any) -> list[dict[str, Any]]:
    """Validate and normalize a JSON command payload."""

    commands = payload.get("commands") if isinstance(payload, dict) else payload
    if isinstance(payload, dict) and "function" in payload:
        commands = [payload]
    if not isinstance(commands, list):
        raise ValueError("JSON must be a command object, command list, or contain a 'commands' list")
    normalized: list[dict[str, Any]] = []
    for index, command in enumerate(commands, start=1):
        if not isinstance(command, dict):
            raise ValueError(f"Command {index} must be an object")
        function_name = command.get("function") or command.get("name")
        arguments = command.get("arguments", command.get("params", {}))
        if not isinstance(function_name, str) or not function_name:
            raise ValueError(f"Command {index} is missing 'function'")
        if not isinstance(arguments, dict):
            raise ValueError(f"Arguments for command {index} must be an object")
        normalized.append({"function": function_name, "arguments": arguments})
    return normalized


def execute_commands(functions: dict[str, Callable[..., Any]], commands: list[dict[str, Any]], session: dict[str, Any], callback: Callable[[ExecutionResult], None] | None = None) -> list[ExecutionResult]:
    """Execute JSON commands sequentially, preserving ``$last`` semantics."""

    results: list[ExecutionResult] = []
    for command in commands:
        function_name = command["function"]
        function = functions.get(function_name)
        if function is None:
            result = ExecutionResult(function_name, False, error=f"Unknown function: {function_name}")
        else:
            result = execute_with_arguments(function, command["arguments"], session)
        results.append(result)
        if callback is not None:
            callback(result)
    return results


def execute(function: Callable[..., Any], session: dict[str, Any]) -> None:
    """Preserve the original interactive terminal execution interface."""

    print(f"\nFunction: {function.__name__}")
    print(inspect.getdoc(function) or "")
    values: dict[str, Any] = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if parameter.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            raise TypeError(f"Unsupported parameter kind for {name}: {parameter.kind}")
        default = parameter.default
        prompt = f"Value for {name}"
        if default is not inspect.Parameter.empty:
            prompt += f" [default: {default}]"
        values[name] = input(prompt + ": ")
    result = execute_with_arguments(function, values, session)
    if result.ok:
        print(f"\nCompleted in {result.elapsed:.4f} s")
        print(f"Result type: {type(result.value).__name__}")
        print(str(result.value)[:5000])
    else:
        print(result.traceback_text, end="")
