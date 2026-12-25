
"""Backtest_v4 application settings and local workspace.

Version: 1.0.0

Configuration precedence:
    defaults < global settings < environment overrides

Environment files never overwrite global settings automatically.
All relative paths are resolved against the project root.
"""

from __future__ import annotations
import sys

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping


__version__ = "1.2.0"


MARKET_DATA_POLICIES = (
    "strict",
    "skip_annotated",
    "retry_then_skip_annotated",
    "ask_each_time",
)


def validate_market_data_policy(policy):
    """Validate a market data handling policy."""
    if (
        not isinstance(policy, str)
        or policy not in MARKET_DATA_POLICIES
    ):
        raise ValueError(
            f"Unsupported market data policy: {policy!r}"
        )
    return policy


DEFAULTS: dict[str, Any] = {
    "environment_file": "",
    "application": {
        "history": {
            "default_years": 10,
            "start_rule": "anniversary",
        },
    },
    "storage": {
        "root": "workspace",
        "paths": {
            "imports": "",
            "exports": "",
            "backtests": "",
            "reports": "",
            "logs": "",
            "environments": "",
        },
    },
    "backtest": {
        "initial_cash": "1000000",
        "commission_rate": "0",
        "sell_tax_rate": "0",
    },
    "benchmark": {"enabled": True, "symbol": "^TWII", "market": "TWSE", "calendar_exchange": "XTAI"},
    "position_management": {"enabled": False, "mode": "ratio", "buy_pct": "100", "sell_pct": "100", "quantity": "1000", "amount": "100000", "basis": "available"},
    "task_queue": {
        "error_policy": "skip_annotated",
    },
    "computing": {
        "execution_mode": "multiprocessing",
        "max_workers": 8,
        "backend": "numba",
        "batch_size": 8,
        "result_mode": "full",
    },
    "market": {
        "default_instrument": "2330.TW",
        "default_interval": "1d",
        "missing_data_policy": "strict",
        "cache_enabled": True,
        "cache_file": "workspace/cache/market/provider.sqlite3",
        "cache_max_age_hours": 0,
    },
    "indicator_research": {
        "rsv_periods": "5,9,10,20",
        "forward_periods": "5",
        "price_basis": "adjusted",
        "include_ohlcv": True,
        "excel_language": "zh",
        "excel_decimal_places": 2,
    },
    "interface": {
        "theme": "system",
        "language": "zh-TW",
    },
}


def validate_market_cache_options(market):
    enabled = market.get("cache_enabled", DEFAULTS["market"]["cache_enabled"])
    path = market.get("cache_file", DEFAULTS["market"]["cache_file"])
    hours = market.get("cache_max_age_hours", DEFAULTS["market"]["cache_max_age_hours"])
    if type(enabled) is not bool:
        raise ValueError("market.cache_enabled must be boolean.")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("market.cache_file must be a nonempty path.")
    if type(hours) is not int or hours < 0:
        raise ValueError("market.cache_max_age_hours must be a non-negative integer.")
    return enabled, path, hours


def validate_research_excel_options(research):
    """Presentation settings only; never alter stored numerical values."""
    language = research.get("excel_language")
    digits = research.get("excel_decimal_places")
    if language not in ("zh", "en", "both"):
        raise ValueError("Invalid indicator_research.excel_language.")
    if type(digits) is not int or not 0 <= digits <= 15:
        raise ValueError("indicator_research.excel_decimal_places must be an integer from 0 to 15.")
    return language, digits


def _merge(
    base: dict[str, Any],
    overrides: Mapping[str, Any],
) -> dict[str, Any]:
    """Recursively merge dictionaries without modifying inputs."""
    result = copy.deepcopy(base)

    for key, value in overrides.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = _merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)

    return result


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)

    with path.open("r", encoding="utf-8") as stream:
        data = json.load(stream)

    if not isinstance(data, dict):
        raise ValueError(
            f"Configuration root must be an object: {path}"
        )

    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    """Write atomically; do not truncate existing settings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".settings-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(
                data,
                stream,
                indent=2,
                ensure_ascii=False,
            )
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, path)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class AppSettings:
    """Settings manager shared by the desktop GUI.

    Unknown configuration keys are preserved to support expansion.
    """

    def __init__(
        self,
        project_root: str | Path | None = None,
        global_file: str | Path = "config/settings.json",
    ) -> None:
        if project_root is None:
            project_root = (
                Path(sys.executable).resolve().parent
                if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[2]
            )

        self.project_root = Path(project_root).resolve()
        self.global_path = self.resolve_path(global_file)

    def resolve_path(self, value: str | Path) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.project_root / path
        return path.resolve()

    def load_global(self) -> dict[str, Any]:
        print(f"[DEBUG][Computing] settings path={self.global_path}", flush=True)
        if not self.global_path.exists():
            print("[DEBUG][Computing] settings file absent; computing=<missing>", flush=True)
            print(f"[DEBUG][Computing] merged computing={DEFAULTS['computing']!r}", flush=True)
            return copy.deepcopy(DEFAULTS)

        settings = _read_json(self.global_path)
        print(f"[DEBUG][Computing] file computing={settings.get('computing', '<missing>')!r}", flush=True)
        merged = _merge(DEFAULTS, settings)
        print(f"[DEBUG][Computing] merged computing={merged.get('computing', '<missing>')!r}", flush=True)
        self._validate_computing(merged)
        validate_research_excel_options(merged["indicator_research"])
        from backend.backtest.position_management import normalize_position_management
        normalize_position_management(merged["position_management"])
        from backend.backtest.benchmark_analysis import normalize_benchmark
        normalize_benchmark(merged["benchmark"])
        return merged

    def save_global(self, settings: Mapping[str, Any]) -> None:
        if not isinstance(settings, Mapping):
            raise TypeError("Settings must be a mapping.")

        merged = _merge(self.load_global(), settings)
        self._validate(merged)
        _write_json(self.global_path, merged)

    def effective(
        self,
        environment_file: str | Path | None = None,
    ) -> dict[str, Any]:
        """Load effective settings with optional environment overrides."""
        settings = self.load_global()

        if environment_file is None:
            environment_file = settings.get(
                "environment_file", ""
            )

        if environment_file:
            overrides = _read_json(
                self.resolve_path(environment_file)
            )
            overrides.pop("computing", None)
            settings = _merge(settings, overrides)

        self._validate(settings)
        return settings

    def market_policy_context(self, settings=None, override=None):
        """Resolve and identify the policy without altering saved settings."""
        if settings is None:
            settings = self.effective()
        if override is not None:
            return validate_market_data_policy(override), "backtest_environment"
        policy = validate_market_data_policy(settings["market"]["missing_data_policy"])
        env = settings.get("environment_file")
        if env:
            raw = _read_json(self.resolve_path(env))
            if "missing_data_policy" in raw.get("market", {}):
                return policy, "application_environment:" + str(env)
        if self.global_path.is_file():
            raw = _read_json(self.global_path)
            if "missing_data_policy" in raw.get("market", {}):
                return policy, "global:" + str(self.global_path)
        return policy, "defaults"

    def select_environment(
        self,
        environment_file: str | Path | None,
    ) -> None:
        """Persist the selected environment file in global settings."""
        name = (
            str(self.resolve_path(environment_file))
            if environment_file
            else ""
        )

        if name:
            # Validate before changing the global configuration.
            self.effective(name)

        self.save_global({"environment_file": name})

    def workspace(
        self,
        settings: Mapping[str, Any] | None = None,
        create: bool = True,
    ) -> Path:
        if settings is None:
            settings = self.effective()

        self._validate(settings)
        root = self.resolve_path(settings["storage"]["root"])

        if create:
            root.mkdir(parents=True, exist_ok=True)

        return root

    def output_directory(
        self,
        category: str,
        settings: Mapping[str, Any] | None = None,
    ) -> Path:
        """Create a named subdirectory under the selected workspace."""
        if (
            not isinstance(category, str)
            or not category
            or category in (".", "..")
            or "/" in category
            or "\\" in category
            or ":" in category
        ):
            raise ValueError("Invalid output category.")

        if settings is None:
            settings = self.effective()

        self._validate(settings)

        paths = settings["storage"].get("paths", {})
        custom_path = paths.get(category, "")

        if custom_path:
            path = self.resolve_path(custom_path)
        else:
            path = self.workspace(settings) / category

        path.mkdir(parents=True, exist_ok=True)
        return path

    def prepare_workspace(
        self,
        settings: Mapping[str, Any] | None = None,
    ) -> dict[str, Path]:
        categories = (
            "imports",
            "exports",
            "backtests",
            "reports",
            "logs",
            "environments",
        )
        return {
            category: self.output_directory(category, settings)
            for category in categories
        }

    def replace_global(
        self,
        settings: Mapping[str, Any],
    ) -> None:
        """Replace global settings while retaining built-in defaults.

        Unlike save_global(), this does not preserve custom keys
        omitted from the replacement document.
        """
        if not isinstance(settings, Mapping):
            raise TypeError("Settings must be a mapping.")

        replacement = _merge(
            DEFAULTS,
            dict(settings),
        )
        self._validate(replacement)
        _write_json(self.global_path, replacement)

    def load_environment(self) -> dict[str, Any]:
        """Return raw environment overrides without inherited values."""
        global_settings = self.load_global()
        self._validate(global_settings)

        filename = global_settings.get("environment_file", "")

        if not filename:
            return {}

        path = self.resolve_path(filename)

        if path == self.global_path:
            raise ValueError(
                "Environment file cannot be the global settings file."
            )

        return _read_json(path)

    def save_environment(
        self,
        overrides: Mapping[str, Any],
    ) -> None:
        """Replace environment overrides without changing global settings."""
        if not isinstance(overrides, Mapping):
            raise TypeError("Overrides must be a mapping.")

        global_settings = self.load_global()
        self._validate(global_settings)

        filename = global_settings.get("environment_file", "")

        if not filename:
            raise ValueError("No environment file selected.")

        path = self.resolve_path(filename)

        if path == self.global_path:
            raise ValueError(
                "Environment file cannot be the global settings file."
            )

        if not path.is_file():
            raise FileNotFoundError(path)

        replacement = _merge({}, dict(overrides))
        existing = _read_json(path)
        if "computing" in replacement and replacement.get("computing") != existing.get("computing"):
            raise ValueError("computing 只能在全域設定中修改。")
        if "computing" not in existing and "computing" in replacement:
            raise ValueError("computing 只能在全域設定中修改。")
        effective_settings = _merge(
            global_settings,
            {key: value for key, value in replacement.items() if key != "computing"},
        )

        self._validate(effective_settings)
        _write_json(path, replacement)

    @staticmethod
    def _validate_computing(settings: Mapping[str, Any]) -> None:
        computing = settings.get("computing")
        if not isinstance(computing, dict):
            raise ValueError("computing must be an object.")
        mode = computing.get("execution_mode")
        if mode not in (
            "sequential", "multithreading", "multiprocessing"
        ):
            raise ValueError("Invalid computing execution mode.")

        if computing.get("backend") not in (
            "python", "numpy", "numba"
        ):
            raise ValueError("Invalid backtest backend.")

        batch_size = computing.get("batch_size")
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("Invalid computing batch size.")

        if computing.get("result_mode") not in (
            "summary", "full"
        ):
            raise ValueError("Invalid backtest result mode.")
        workers = computing.get("max_workers")
        if type(workers) is not int or workers < 1:
            raise ValueError("computing.max_workers must be a positive integer.")
        if os.name == "nt" and mode == "multiprocessing" and workers > 61:
            raise ValueError("Windows multiprocessing supports at most 61 workers.")

    @staticmethod
    def _validate(settings: Mapping[str, Any]) -> None:
        AppSettings._validate_computing(settings)
        from backend.backtest.position_management import normalize_position_management
        normalize_position_management(settings.get("position_management"))
        from backend.backtest.benchmark_analysis import normalize_benchmark
        normalize_benchmark(settings.get("benchmark"))

        research = settings.get("indicator_research")
        if not isinstance(research, dict):
            raise ValueError("indicator_research must be an object.")
        validate_research_excel_options(research)
        for key in ("rsv_periods", "forward_periods"):
            if not isinstance(research.get(key), str) or not research[key].strip():
                raise ValueError(f"Invalid indicator_research.{key}")
        if research.get("price_basis") not in ("raw", "adjusted"):
            raise ValueError("Invalid indicator research price basis.")
        if type(research.get("include_ohlcv")) is not bool:
            raise ValueError("Invalid indicator research OHLCV option.")

        queue = settings.get("task_queue")

        if not isinstance(queue, dict):
            raise ValueError("task_queue must be an object.")

        if queue.get("error_policy") not in (
            "skip_annotated", "strict"
        ):
            raise ValueError("Invalid task queue error policy.")

        storage = settings.get("storage")
        if not isinstance(storage, dict):
            raise ValueError("storage must be an object.")

        root = storage.get("root")
        if not isinstance(root, str) or not root.strip():
            raise ValueError("storage.root must be a nonempty path.")

        env = settings.get("environment_file", "")
        if not isinstance(env, str):
            raise ValueError("environment_file must be a string.")

        paths = storage.get("paths", {})

        if not isinstance(paths, dict):
            raise ValueError("storage.paths must be an object.")

        for category, filename in paths.items():
            if not isinstance(category, str) or not category:
                raise ValueError("Invalid storage path category.")

            if not isinstance(filename, str):
                raise ValueError(
                    f"storage.paths.{category} must be a string."
                )

        application = settings.get("application", {})
        if not isinstance(application, dict):
            raise ValueError("application must be an object.")

        history = application.get("history", {})
        if not isinstance(history, dict):
            raise ValueError(
                "application.history must be an object."
            )

        years = history.get("default_years", 10)
        if isinstance(years, bool) or not isinstance(years, int):
            raise ValueError(
                "application.history.default_years must be an integer."
            )

        if years <= 0:
            raise ValueError(
                "application.history.default_years must be positive."
            )

        rule = history.get("start_rule", "anniversary")
        if rule not in ("anniversary", "year_start"):
            raise ValueError(
                "Unsupported application.history.start_rule."
            )

        market = settings.get("market", {})
        if not isinstance(market, dict):
            raise ValueError("market must be an object.")

        validate_market_cache_options(market)

        missing_data_policy = market.get(
            "missing_data_policy",
            "strict",
        )

        try:
            validate_market_data_policy(missing_data_policy)
        except ValueError as exc:
            raise ValueError(
                "market.missing_data_policy must be one of: "
                + ", ".join(MARKET_DATA_POLICIES)
            ) from exc
