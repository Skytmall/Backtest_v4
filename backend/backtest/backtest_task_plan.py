
"""GUI-independent backtest task planning."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import product
from math import prod
from uuid import uuid4
from typing import Any

from backend.strategies.strategy_registry import (
    get_strategy_definition,
    validate_parameter,
    validate_strategy_parameters,
    create_strategy_with_parameters,
)


__version__ = "1.1.0"

DEFAULT_MAX_TASKS = 1_000_000


def _positive_limit(value):

    if type(value) is not int or value <= 0:
        raise ValueError("Invalid task limit.")

    return value


def normalize_settings(settings):

    defaults = {
        "initial_cash": "1000000",
        "commission_rate": "0",
        "sell_tax_rate": "0",
        "backend": "numba",
        "result_mode": "summary",
        "allow_backend_fallback": False,
        "verify_signals": False,
        "legacy_full_result": False,
        "position_management": None,
    }

    if not isinstance(settings, dict):
        raise TypeError("Settings must be a dictionary.")

    unknown = set(settings) - set(defaults)

    if unknown:
        raise ValueError(
            f"Unknown settings: {unknown}"
        )

    values = {**defaults, **settings}
    from backend.backtest.position_management import normalize_position_management
    values["position_management"] = normalize_position_management(values["position_management"])

    for key in (
        "initial_cash",
        "commission_rate",
        "sell_tax_rate",
    ):

        if isinstance(values[key], bool):
            raise ValueError(f"Invalid setting: {key}")

        try:
            value = Decimal(str(values[key]))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(
                f"Invalid numeric setting: {key}"
            ) from exc

        if not value.is_finite() or value < 0:
            raise ValueError(f"Invalid setting: {key}")

        if key == "initial_cash" and value <= 0:
            raise ValueError(
                "Initial cash must be positive."
            )

        values[key] = str(value)

    if values["backend"] not in (
        "python", "numpy", "numba"
    ):
        raise ValueError("Unsupported backtest backend.")

    if values["result_mode"] not in (
        "summary", "full"
    ):
        raise ValueError("Invalid result mode.")

    for key in (
        "allow_backend_fallback",
        "verify_signals",
        "legacy_full_result",
    ):

        if type(values[key]) is not bool:
            raise TypeError(f"{key} must be boolean.")

    return values


def expand_parameter_values(
    parameter,
    specification,
    max_values=DEFAULT_MAX_TASKS,
):

    _positive_limit(max_values)

    if not isinstance(specification, dict):
        raise TypeError("Invalid parameter specification.")

    mode = specification.get("mode")
    fields = specification.get("fields")

    if mode not in ("fixed", "range", "list"):
        raise ValueError("Invalid parameter mode.")

    expected = 3 if mode == "range" else 1

    if (
        not isinstance(fields, list)
        or len(fields) != expected
        or not all(isinstance(v, str) for v in fields)
    ):
        raise ValueError("Invalid parameter fields.")

    if mode == "fixed":

        raw = [fields[0]]

    elif mode == "list":

        raw = fields[0].replace("，", ",").split(",")

        if any(not value.strip() for value in raw):
            raise ValueError("Empty parameter value.")

    else:

        try:
            start, end, step = (
                Decimal(value.strip())
                for value in fields
            )

        except InvalidOperation as exc:
            raise ValueError(
                "Invalid parameter range."
            ) from exc

        if not all(
            value.is_finite()
            for value in (start, end, step)
        ):
            raise ValueError("Non-finite parameter range.")

        if step <= 0 or start > end:
            raise ValueError("Invalid parameter range.")

        count = int((end - start) // step) + 1

        if count > max_values:
            raise ValueError("Parameter range too large.")

        raw = [
            str(start + step * index)
            for index in range(count)
        ]

    if len(raw) > max_values:
        raise ValueError("Too many parameter values.")

    return tuple(dict.fromkeys(

        validate_parameter(
            parameter,
            value.strip(),
        )

        for value in raw
    ))


def parameter_candidates(
    strategy_key,
    specifications,
    max_candidates=DEFAULT_MAX_TASKS,
):

    _positive_limit(max_candidates)

    definition = get_strategy_definition(
        strategy_key
    )

    if not isinstance(specifications, dict):
        raise TypeError("Invalid parameter specifications.")

    allowed = {
        parameter.key
        for parameter in definition.parameters
    }

    unexpected = set(specifications) - allowed

    if unexpected:
        raise ValueError(
            f"Unknown strategy parameters: {unexpected}"
        )

    values = []

    for parameter in definition.parameters:

        specification = specifications.get(

            parameter.key,

            {
                "mode": "fixed",
                "fields": [parameter.default],
            },
        )

        values.append(
            expand_parameter_values(
                parameter,
                specification,
                max_values=max_candidates,
            )
        )

    if prod(len(value) for value in values) > max_candidates:
        raise ValueError("Too many parameter combinations.")

    keys = tuple(
        parameter.key
        for parameter in definition.parameters
    )

    for row in product(*values):

        yield dict(zip(keys, row))


@dataclass(frozen=True, slots=True)
class BacktestTaskSpec:

    task_id: str
    instrument: str
    strategy_key: str

    parameter_items: tuple
    setting_items: tuple

    @property
    def parameters(self):

        return dict(self.parameter_items)

    @property
    def settings(self):

        return dict(self.setting_items)

    def worker_arguments(self):

        return (
            self.instrument,
            self.strategy_key,
            self.parameters,
            self.settings,
        )


@dataclass(frozen=True, slots=True)
class RejectedCombination:

    strategy_key: str
    parameter_items: tuple
    reason: str

    @property
    def parameters(self):

        return dict(self.parameter_items)


@dataclass(frozen=True, slots=True)
class BacktestTaskPlan:

    plan_id: str
    instruments: tuple[str, ...]
    tasks: tuple[BacktestTaskSpec, ...]
    rejected: tuple[RejectedCombination, ...]

    duplicate_combinations: int
    duplicate_instruments: int

    setting_items: tuple

    @property
    def task_count(self):

        return len(self.tasks)

    @property
    def settings(self):

        return dict(self.setting_items)

    @property
    def strategy_keys(self):

        return tuple(dict.fromkeys(
            task.strategy_key
            for task in self.tasks
        ))

    def get_info(self):

        return {
            "plan_id": self.plan_id,
            "task_count": self.task_count,
            "instruments": list(self.instruments),
            "strategy_keys": list(self.strategy_keys),
            "rejected_combinations": len(self.rejected),
            "duplicate_combinations":
                self.duplicate_combinations,
            "duplicate_instruments":
                self.duplicate_instruments,
            "settings": self.settings,
        }


@dataclass(frozen=True, slots=True)
class BacktestTaskResult:

    task: BacktestTaskSpec
    result: Any
    error: str | None
    profiling_report: dict | None = None

    @property
    def task_id(self):

        return self.task.task_id

    @property
    def success(self):

        return (
            self.result is not None
            and self.error is None
        )

    @property
    def instrument(self):

        return self.task.instrument

    @property
    def strategy_key(self):

        return self.task.strategy_key

    @property
    def parameters(self):

        return self.task.parameters

    def legacy_row(self):

        return (
            self.parameters,
            self.result,
            self.error,
        )


class BacktestTaskGenerator:

    def __init__(
        self,
        *,
        max_tasks=DEFAULT_MAX_TASKS,
        skip_invalid=False,
    ):

        self.max_tasks = _positive_limit(max_tasks)

        if type(skip_invalid) is not bool:
            raise TypeError("skip_invalid must be boolean.")

        self.skip_invalid = skip_invalid

    def generate(
        self,
        instruments,
        strategies,
        settings,
    ):

        if not isinstance(instruments, (list, tuple)):
            raise TypeError("Invalid instrument collection.")

        if not instruments:
            raise ValueError("No instruments supplied.")

        if not all(
            isinstance(value, str) and value.strip()
            for value in instruments
        ):
            raise ValueError("Invalid instrument.")

        unique_instruments = tuple(dict.fromkeys(
            value.strip()
            for value in instruments
        ))

        if len(unique_instruments) > self.max_tasks:
            raise ValueError("Too many instruments.")

        if (
            not isinstance(strategies, (list, tuple))
            or not strategies
        ):
            raise ValueError("No strategies supplied.")

        normalized_settings = normalize_settings(settings)

        setting_items = tuple(
            normalized_settings.items()
        )

        unique = {}
        rejected = []
        duplicate_count = 0
        candidate_count = 0

        max_candidates = (
            self.max_tasks // len(unique_instruments)
        )

        for entry in strategies:

            if not isinstance(entry, dict):
                raise TypeError("Invalid strategy entry.")

            unknown = set(entry) - {
                "strategy_key",
                "parameter_sets",
                "parameter_specifications",
            }

            if unknown:
                raise ValueError(
                    f"Unknown strategy fields: {unknown}"
                )

            strategy_key = entry["strategy_key"]

            get_strategy_definition(strategy_key)

            has_sets = "parameter_sets" in entry
            has_specs = "parameter_specifications" in entry

            if has_sets == has_specs:
                raise ValueError(
                    "Supply exactly one parameter input mode."
                )

            if has_sets:

                candidates = entry["parameter_sets"]

                if (
                    not isinstance(candidates, list)
                    or not candidates
                ):
                    raise ValueError("Invalid parameter sets.")

            else:

                candidates = parameter_candidates(

                    strategy_key,

                    entry["parameter_specifications"],

                    max_candidates=max_candidates,
                )

            for candidate in candidates:

                candidate_count += 1

                if candidate_count > max_candidates:
                    raise ValueError(
                        "Candidate task limit exceeded."
                    )

                try:

                    parameters = validate_strategy_parameters(
                        strategy_key,
                        candidate,
                    )

                    items = tuple(
                        sorted(parameters.items())
                    )

                    identity = (
                        strategy_key,
                        items,
                    )

                    if identity in unique:

                        duplicate_count += 1
                        continue

                    # Validate cross-parameter constraints
                    # through the existing strategy factory.

                    create_strategy_with_parameters(
                        strategy_key,
                        parameters,
                    )

                except ValueError as exc:

                    if not self.skip_invalid:
                        raise

                    rejected.append(
                        RejectedCombination(
                            strategy_key,
                            tuple(candidate.items()),
                            str(exc),
                        )
                    )

                    continue

                unique[identity] = items

        if not unique:
            raise ValueError("No valid backtest combinations.")

        plan_id = uuid4().hex

        tasks = []

        for strategy_key, items in unique:

            for instrument in unique_instruments:

                task_id = (
                    f"{plan_id}:{len(tasks) + 1}"
                )

                tasks.append(
                    BacktestTaskSpec(
                        task_id=task_id,
                        instrument=instrument,
                        strategy_key=strategy_key,
                        parameter_items=items,
                        setting_items=setting_items,
                    )
                )

        return BacktestTaskPlan(

            plan_id=plan_id,

            instruments=unique_instruments,

            tasks=tuple(tasks),

            rejected=tuple(rejected),

            duplicate_combinations=duplicate_count,

            duplicate_instruments=(
                len(instruments)
                - len(unique_instruments)
            ),

            setting_items=setting_items,
        )


def get_backtest_task_plan_info():

    """Describe task planning capabilities.

    @debug
    """

    return {
        "module": "backtest_task_plan",
        "version": __version__,
        "multi_instrument": True,
        "multi_strategy": True,
        "parameter_expansion": True,
        "parameter_validation": True,
        "parameter_deduplication": True,
        "task_identity": True,
        "immutable_task_spec": True,
        "materialized_plan": True,
        "persistent_result_cache": False,
        "legacy_full_result_supported": True,
        "legacy_full_result_default": False,
        "legacy_full_result_boolean_validation": True,
        "default_max_tasks": DEFAULT_MAX_TASKS,
    }
