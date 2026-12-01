
"""Backtest environment file management.

Version: 1.0.0
"""

from __future__ import annotations

import json
import os
import tempfile

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


__version__ = "1.0.0"

FORMAT_VERSION = "2.0.0"
LEGACY_FORMAT_VERSION = "1.0.0"
APPLICATION = "Backtest_v4"
FILE_TYPE = "backtest_environment"

REQUIRED_FIELDS = (
    "source_mode",
    "csv_filename",
    "database_filename",
    "batch_selection",
    "instrument",
    "strategy_key",
    "parameter_specifications",
    "parameter_sets",
    "initial_cash",
    "commission_rate",
    "sell_tax_rate",
    "filter_dates",
    "start_date",
    "end_date",
    "missing_data_policy",
)


def _json_default(value: Any) -> Any:

    if isinstance(value, Decimal):
        return str(value)

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, Path):
        return str(value)

    raise TypeError(
        f"Unsupported JSON type: {type(value).__name__}"
    )


def _validate_legacy_environment(data: dict) -> dict:
    """Validate the environment file structure."""

    if not isinstance(data, dict):
        raise ValueError("環境檔必須為 JSON 物件。")

    if data.get("application") != APPLICATION:
        raise ValueError("不支援的應用程式環境檔。")

    if data.get("file_type") != FILE_TYPE:
        raise ValueError("不是股票回測環境檔。")

    if data.get("format_version") != LEGACY_FORMAT_VERSION:
        raise ValueError("不支援的環境檔版本。")

    params = data.get("parameters")

    if not isinstance(params, dict):
        raise ValueError("缺少回測參數物件。")

    missing = [
        key for key in REQUIRED_FIELDS
        if key not in params
    ]

    if missing:
        raise ValueError(
            f"環境檔缺少欄位：{', '.join(missing)}"
        )

    if params["source_mode"] not in (
        "csv", "sqlite", "yfinance"
    ):
        raise ValueError("不支援的資料來源。")

    for key in (
        "csv_filename",
        "database_filename",
        "instrument",
        "strategy_key",
        "missing_data_policy",
    ):
        if not isinstance(params[key], str):
            raise ValueError(f"{key} 必須為字串。")

    if not params["instrument"].strip():
        raise ValueError("股票代碼不得為空。")

    if not params["strategy_key"].strip():
        raise ValueError("策略識別名稱不得為空。")

    if params["source_mode"] == "sqlite":

        batch = params["batch_selection"]

        if (
            not params["database_filename"]
            or not isinstance(batch, (list, tuple))
            or len(batch) != 3
            or not all(
                isinstance(item, str) and item
                for item in batch
            )
        ):
            raise ValueError("SQLite 批次設定不完整。")

        if batch[0] != params["instrument"]:
            raise ValueError("SQLite 股票代碼不一致。")

    if (
        params["source_mode"] == "csv"
        and not params["csv_filename"]
    ):
        raise ValueError("缺少 CSV 檔案路徑。")

    if params["source_mode"] == "yfinance":

        symbol = params["instrument"].upper()

        if (
            not symbol.endswith(".TW")
            or not symbol[:-3].isdigit()
        ):
            raise ValueError("無效的 TWSE 股票代碼。")

        if params["filter_dates"] is not True:
            raise ValueError("yfinance 必須啟用日期篩選。")

    if type(params["filter_dates"]) is not bool:
        raise ValueError("日期篩選設定無效。")

    if not isinstance(params["start_date"], str):
        raise ValueError("開始日期格式錯誤。")

    if not isinstance(params["end_date"], str):
        raise ValueError("結束日期格式錯誤。")

    start = date.fromisoformat(params["start_date"])
    end = date.fromisoformat(params["end_date"])

    if params["filter_dates"] and start > end:
        raise ValueError("開始日期不得晚於結束日期。")

    for key in (
        "initial_cash",
        "commission_rate",
        "sell_tax_rate",
    ):

        if not isinstance(params[key], str):
            raise ValueError(f"{key} 必須為數值字串。")

        try:
            value = Decimal(params[key])
        except Exception as exc:
            raise ValueError(
                f"{key} 數值無效。"
            ) from exc

        if not value.is_finite() or value < 0:
            raise ValueError(f"{key} 數值無效。")

        if key == "initial_cash" and value <= 0:
            raise ValueError("初始資金必須大於零。")

    if params["missing_data_policy"] not in (
        "strict",
        "skip_annotated",
        "retry_then_skip_annotated",
        "ask_each_time",
    ):
        raise ValueError("無效的資料缺漏處理方式。")

    specifications = params["parameter_specifications"]

    if not isinstance(specifications, dict):
        raise ValueError("策略參數設定格式錯誤。")

    for key, specification in specifications.items():

        if not isinstance(specification, dict):
            raise ValueError(f"{key} 參數格式錯誤。")

        mode = specification.get("mode")
        fields = specification.get("fields")

        if mode not in ("fixed", "range", "list"):
            raise ValueError(f"{key} 輸入模式無效。")

        expected = 3 if mode == "range" else 1

        if (
            not isinstance(fields, list)
            or len(fields) != expected
            or not all(
                isinstance(item, str)
                for item in fields
            )
        ):
            raise ValueError(f"{key} 參數欄位格式錯誤。")

    combinations = params["parameter_sets"]

    if (
        not isinstance(combinations, list)
        or not combinations
        or not all(
            isinstance(item, dict)
            for item in combinations
        )
    ):
        raise ValueError("有效參數組合不得為空。")

    result = {key: params[key] for key in REQUIRED_FIELDS}
    if "position_management" in params:
        from backend.backtest.position_management import normalize_position_management
        result["position_management"] = normalize_position_management(params["position_management"])
    if "benchmark" in params:
        from backend.backtest.benchmark_analysis import normalize_benchmark
        result["benchmark"] = normalize_benchmark(params["benchmark"])
    return result



def validate_environment(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("環境檔必須為 JSON 物件。")

    version = data.get("format_version")

    if version == LEGACY_FORMAT_VERSION:
        return _validate_legacy_environment(data)

    if version != FORMAT_VERSION:
        raise ValueError("不支援的環境檔版本。")

    if data.get("application") != APPLICATION:
        raise ValueError("不支援的應用程式環境檔。")

    if data.get("file_type") != FILE_TYPE:
        raise ValueError("不是股票回測環境檔。")

    params = data.get("parameters")

    if not isinstance(params, dict):
        raise ValueError("缺少回測參數。")

    instruments = params.get("instruments")
    strategies = params.get("strategies")

    if (
        not isinstance(instruments, list)
        or not instruments
        or not all(
            isinstance(x, str) and x.strip()
            for x in instruments
        )
    ):
        raise ValueError("股票清單格式錯誤。")

    if len(instruments) != len(set(instruments)):
        raise ValueError("股票清單包含重複標的。")

    if (
        not isinstance(strategies, list)
        or not strategies
        or not all(isinstance(x, dict) for x in strategies)
    ):
        raise ValueError("策略清單格式錯誤。")

    if (
        params.get("source_mode") != "yfinance"
        and len(instruments) != 1
    ):
        raise ValueError("目前此資料來源只支援單股票。")

    clean_strategies = []
    seen = set()

    for strategy in strategies:
        key = strategy.get("strategy_key")
        backend = strategy.get("backend")

        if not isinstance(key, str) or not key:
            raise ValueError("策略識別名稱錯誤。")

        if key in seen:
            raise ValueError("策略重複。")

        seen.add(key)

        if backend not in (
            "global", "python", "numpy", "numba"
        ):
            raise ValueError("無效的策略後端。")

        for instrument in instruments:
            legacy = dict(params)

            legacy.update({
                "instrument": instrument,
                "strategy_key": key,
                "parameter_specifications":
                    strategy.get("parameter_specifications"),
                "parameter_sets":
                    strategy.get("parameter_sets"),
            })

            checked = _validate_legacy_environment({
                "application": APPLICATION,
                "file_type": FILE_TYPE,
                "format_version": LEGACY_FORMAT_VERSION,
                "parameters": legacy,
            })

        clean_strategies.append({
            "strategy_key": key,
            "backend": backend,
            "parameter_specifications":
                checked["parameter_specifications"],
            "parameter_sets":
                checked["parameter_sets"],
        })

    result = dict(checked)
    first = clean_strategies[0]

    result.update({
        "instrument": instruments[0],
        "instruments": list(instruments),
        "strategies": clean_strategies,
        "strategy_key": first["strategy_key"],
        "parameter_specifications":
            first["parameter_specifications"],
        "parameter_sets": first["parameter_sets"],
    })

    return result


def create_environment(parameters: dict) -> dict:
    """Create a versioned environment document."""

    data = {
        "application": APPLICATION,
        "file_type": FILE_TYPE,
        "format_version": (
            FORMAT_VERSION
            if "strategies" in parameters
            else LEGACY_FORMAT_VERSION
        ),
        "created_at": datetime.now().astimezone().isoformat(),
        "parameters": parameters,
    }

    data["parameters"] = validate_environment(data)

    return data


def load_environment(path: str | Path) -> dict:
    """Load and validate an environment file."""

    path = Path(path)

    with path.open("r", encoding="utf-8-sig") as stream:
        data = json.load(stream)

    return validate_environment(data)


def save_environment(
    path: str | Path,
    parameters: dict,
) -> Path:
    """Save an environment file atomically."""

    path = Path(path)

    if path.suffix.lower() != ".json":
        path = path.with_suffix(".json")

    document = create_environment(parameters)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".backtest-environment-",
            suffix=".tmp",
            delete=False,
        ) as stream:

            temporary = Path(stream.name)

            json.dump(
                document,
                stream,
                ensure_ascii=False,
                indent=2,
                default=_json_default,
                allow_nan=False,
            )

            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, path)

    finally:

        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return path
