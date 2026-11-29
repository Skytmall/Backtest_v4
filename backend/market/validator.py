"""
市場資料品質驗證模組（Market Data Validator）。

依據統一市場資料規格進行資料驗證。

本模組與資料供應商無關，不負責資料下載、
格式轉換、資料修正及永久儲存。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from numbers import Real
from typing import Any
from zoneinfo import ZoneInfo

import math
import numpy as np
import pandas as pd

from backend.market.schema import (
    SCHEMA_VERSION,
    get_schema,
    EventType,
    ValidationStatus,
)


VALIDATOR_VERSION = "2.0.0"


# ==================================================
# 驗證報告
# ==================================================

def _create_report(
    validation_type: str,
    total_rows: int = 0,
) -> dict[str, Any]:
    """建立標準化驗證報告。"""

    return {
        "validator_version": VALIDATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "validation_type": validation_type,
        "validated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": ValidationStatus.PENDING.value,
        "valid": False,
        "total_rows": total_rows,
        "valid_rows": 0,
        "invalid_rows": 0,
        "error_count": 0,
        "warning_count": 0,
        "errors": [],
        "warnings": [],
        "statistics": {},
    }


def _add_issue(
    report: dict,
    severity: str,
    code: str,
    message: str,
    field: str | None = None,
    rows: list[int] | None = None,
) -> None:
    """新增驗證異常紀錄。"""

    issue = {
        "code": code,
        "message": message,
        "field": field,
        "rows": rows if rows is not None else [],
    }

    if severity == "error":
        report["errors"].append(issue)

    elif severity == "warning":
        report["warnings"].append(issue)

    else:
        raise ValueError(
            f"Unknown severity: {severity}"
        )


def _finalize_report(report: dict) -> dict:
    """計算驗證結果及最終狀態。"""

    invalid_rows = set()

    for issue in report["errors"]:
        invalid_rows.update(issue["rows"])

    report["error_count"] = len(report["errors"])
    report["warning_count"] = len(report["warnings"])

    report["invalid_rows"] = len(invalid_rows)

    report["valid_rows"] = max(
        0,
        report["total_rows"] - len(invalid_rows),
    )

    report["valid"] = report["error_count"] == 0

    if not report["valid"]:

        report["status"] = (
            ValidationStatus.FAILED.value
        )

    elif report["warning_count"]:

        report["status"] = (
            ValidationStatus.PASSED_WITH_WARNINGS.value
        )

    else:

        report["status"] = (
            ValidationStatus.PASSED.value
        )

    return report


# ==================================================
# 基礎資料型態檢查
# ==================================================

def _is_missing(value: Any) -> bool:
    """判斷資料是否為缺失值。"""

    if value is None:
        return True

    if isinstance(value, (list, dict, tuple)):
        return False

    result = pd.isna(value)

    if isinstance(result, (bool, np.bool_)):
        return bool(result)

    return False


def _is_number(value: Any) -> bool:
    """檢查是否為有效且有限的實數。"""

    if isinstance(value, (bool, np.bool_)):
        return False

    if not isinstance(value, Real):
        return False

    return math.isfinite(value)


def _is_datetime(value: Any) -> bool:
    """檢查是否為包含時區的日期時間。"""

    try:

        if isinstance(value, str):
            value = datetime.fromisoformat(value)

        if not isinstance(value, datetime):
            return False

        return value.utcoffset() is not None

    except (ValueError, TypeError, OverflowError):
        return False


def _is_date(value: Any) -> bool:
    """檢查是否為有效日期。"""

    if isinstance(value, datetime):
        return False

    if isinstance(value, date):
        return True

    if isinstance(value, str):

        try:
            parsed = date.fromisoformat(value)
            return parsed.isoformat() == value

        except ValueError:
            return False

    return False


def _matches_type(
    value: Any,
    expected_type: str,
) -> bool:
    """依據 Schema 定義檢查資料型態。"""

    if expected_type == "str":
        return (
            isinstance(value, str)
            and bool(value.strip())
        )

    if expected_type == "float":
        return _is_number(value)

    if expected_type == "datetime":
        return _is_datetime(value)

    if expected_type == "date":
        return _is_date(value)

    if expected_type == "list":
        return isinstance(value, list)

    return False


# ==================================================
# 通用 Schema 驗證
# ==================================================

def _validate_schema(
    data: pd.DataFrame,
    schema_name: str,
    report: dict,
) -> bool:
    """依據 Schema 驗證欄位、型態及允許值。"""

    schema = get_schema(schema_name)

    if data.columns.duplicated().any():

        _add_issue(
            report,
            "error",
            "DUPLICATE_COLUMNS",
            "存在重複欄位。",
            rows=list(range(len(data))),
        )

        return False

    for field, definition in schema.items():

        required = definition["required"]

        if field not in data.columns:

            if required:

                _add_issue(
                    report,
                    "error",
                    "MISSING_FIELD",
                    f"缺少必要欄位：{field}",
                    field,
                    list(range(len(data))),
                )

            continue

        missing_rows = []
        invalid_type_rows = []
        invalid_value_rows = []

        for position, value in enumerate(data[field]):

            if _is_missing(value):

                if required:
                    missing_rows.append(position)

                continue

            if not _matches_type(
                value,
                definition["type"],
            ):

                invalid_type_rows.append(position)
                continue

            allowed = definition.get("allowed")

            if allowed is not None:

                if value not in allowed:
                    invalid_value_rows.append(position)

        if missing_rows:

            _add_issue(
                report,
                "error",
                "MISSING_VALUE",
                f"{field} 存在缺失值。",
                field,
                missing_rows,
            )

        if invalid_type_rows:

            _add_issue(
                report,
                "error",
                "INVALID_TYPE",
                f"{field} 資料型態不符合規格。",
                field,
                invalid_type_rows,
            )

        if invalid_value_rows:

            _add_issue(
                report,
                "error",
                "INVALID_VALUE",
                f"{field} 存在不允許的值。",
                field,
                invalid_value_rows,
            )

    unknown_fields = [
        field
        for field in data.columns
        if field not in schema
    ]

    if unknown_fields:

        _add_issue(
            report,
            "warning",
            "UNKNOWN_FIELDS",
            f"存在未定義欄位：{unknown_fields}",
        )

    return not report["errors"]


def _validate_record(
    record: dict,
    schema_name: str,
    report: dict,
) -> bool:
    """驗證單筆字典格式資料。"""

    if not isinstance(record, dict):

        _add_issue(
            report,
            "error",
            "INVALID_RECORD",
            "資料必須為字典。",
            rows=[0],
        )

        return False

    return _validate_schema(
        pd.DataFrame([record]),
        schema_name,
        report,
    )


def _positions(mask: pd.Series) -> list[int]:
    """取得異常資料的列位置。"""

    return np.flatnonzero(
        mask.fillna(False).to_numpy(dtype=bool)
    ).tolist()


# ==================================================
# 商品識別驗證
# ==================================================

def validate_instrument(
    instrument: dict,
) -> dict[str, Any]:
    """
    驗證標準化商品識別資訊。

    Args:
        instrument: 符合 instrument Schema 的字典。

    Returns:
        dict: 商品資訊驗證報告。

    @debug
    """

    report = _create_report("instrument", 1)

    if not _validate_record(
        instrument,
        "instrument",
        report,
    ):
        return _finalize_report(report)

    try:
        ZoneInfo(instrument["timezone"])

    except (KeyError, ValueError):

        _add_issue(
            report,
            "error",
            "INVALID_TIMEZONE",
            "無效或無法取得的 IANA 時區。",
            "timezone",
            [0],
        )

    currency = instrument["currency"]

    if (
        len(currency) != 3
        or not currency.isascii()
        or not currency.isalpha()
        or not currency.isupper()
    ):

        _add_issue(
            report,
            "warning",
            "UNUSUAL_CURRENCY",
            "幣別不符合常見三碼大寫格式。",
            "currency",
            [0],
        )

    return _finalize_report(report)


# ==================================================
# 市場行情驗證
# ==================================================

def _check_prices(
    data: pd.DataFrame,
    report: dict,
) -> None:
    """驗證 OHLC 價格關係。"""

    conditions = (
        (
            data["high"] < data["low"],
            "HIGH_BELOW_LOW",
            "最高價低於最低價。",
        ),
        (
            data["open"] > data["high"],
            "OPEN_ABOVE_HIGH",
            "開盤價高於最高價。",
        ),
        (
            data["open"] < data["low"],
            "OPEN_BELOW_LOW",
            "開盤價低於最低價。",
        ),
        (
            data["close"] > data["high"],
            "CLOSE_ABOVE_HIGH",
            "收盤價高於最高價。",
        ),
        (
            data["close"] < data["low"],
            "CLOSE_BELOW_LOW",
            "收盤價低於最低價。",
        ),
    )

    for mask, code, message in conditions:

        rows = _positions(mask)

        if rows:

            _add_issue(
                report,
                "error",
                code,
                message,
                rows=rows,
            )

    # 部分金融商品可能存在負價格，
    # 因此核心驗證器不將其一律視為錯誤。

    for field in ("open", "high", "low", "close"):

        rows = _positions(data[field] <= 0)

        if rows:

            _add_issue(
                report,
                "warning",
                "NON_POSITIVE_PRICE",
                "存在非正價格，需依商品類型確認。",
                field,
                rows,
            )


def _check_volume(
    data: pd.DataFrame,
    report: dict,
) -> None:
    """驗證成交量。"""

    rows = _positions(data["volume"] < 0)

    if rows:

        _add_issue(
            report,
            "error",
            "NEGATIVE_VOLUME",
            "成交量不得為負數。",
            "volume",
            rows,
        )

    rows = _positions(data["volume"] == 0)

    if rows:

        _add_issue(
            report,
            "warning",
            "ZERO_VOLUME",
            "存在零成交量紀錄。",
            "volume",
            rows,
        )


def _check_market_timestamps(
    data: pd.DataFrame,
    report: dict,
) -> None:
    """檢查行情時間、重複紀錄及排序。"""

    timestamps = pd.to_datetime(
        data["timestamp"],
        utc=True,
        errors="coerce",
    )

    invalid_rows = _positions(timestamps.isna())

    if invalid_rows:

        _add_issue(
            report,
            "error",
            "INVALID_TIMESTAMP",
            "存在無法解析的行情時間。",
            "timestamp",
            invalid_rows,
        )

        return

    keys = pd.DataFrame({
        "instrument_id": data["instrument_id"],
        "timestamp": timestamps,
        "interval": data["interval"],
    })

    duplicate_rows = _positions(
        keys.duplicated(keep=False)
    )

    if duplicate_rows:

        _add_issue(
            report,
            "error",
            "DUPLICATE_MARKET_DATA",
            "商品、行情時間及頻率組合重複。",
            rows=duplicate_rows,
        )

    groups = keys.groupby(
        ["instrument_id", "interval"],
        sort=False,
    )

    for _, group in groups:

        if not group["timestamp"].is_monotonic_increasing:

            _add_issue(
                report,
                "warning",
                "UNSORTED_TIMESTAMP",
                "行情未依時間順序排列。",
                "timestamp",
                group.index.tolist(),
            )

    report["statistics"]["first_timestamp"] = (
        timestamps.min().isoformat()
    )

    report["statistics"]["last_timestamp"] = (
        timestamps.max().isoformat()
    )


def validate_market_data(
    data: pd.DataFrame,
) -> dict[str, Any]:
    """
    驗證符合 market_data Schema 的市場行情。

    Args:
        data: 標準化行情 DataFrame。

    Returns:
        dict: 市場行情驗證報告。

    @debug
    """

    if not isinstance(data, pd.DataFrame):

        report = _create_report("market_data")

        _add_issue(
            report,
            "error",
            "INVALID_DATA_TYPE",
            "市場行情必須為 DataFrame。",
        )

        return _finalize_report(report)

    report = _create_report(
        "market_data",
        len(data),
    )

    if data.empty:

        _add_issue(
            report,
            "error",
            "EMPTY_DATA",
            "市場行情為空。",
        )

        return _finalize_report(report)

    if not _validate_schema(
        data,
        "market_data",
        report,
    ):
        return _finalize_report(report)

    checked = data.reset_index(drop=True)

    _check_prices(checked, report)
    _check_volume(checked, report)
    _check_market_timestamps(checked, report)

    report["statistics"]["instrument_count"] = int(
        checked["instrument_id"].nunique()
    )

    report["statistics"]["intervals"] = (
        checked["interval"].unique().tolist()
    )

    return _finalize_report(report)


# ==================================================
# 公司行為驗證
# ==================================================

def validate_corporate_actions(
    data: pd.DataFrame,
) -> dict[str, Any]:
    """
    驗證符合 corporate_action Schema 的公司行為。

    Args:
        data: 標準化公司行為 DataFrame。

    Returns:
        dict: 公司行為驗證報告。

    @debug
    """

    if not isinstance(data, pd.DataFrame):

        report = _create_report("corporate_action")

        _add_issue(
            report,
            "error",
            "INVALID_DATA_TYPE",
            "公司行為必須為 DataFrame。",
        )

        return _finalize_report(report)

    report = _create_report(
        "corporate_action",
        len(data),
    )

    if not _validate_schema(
        data,
        "corporate_action",
        report,
    ):
        return _finalize_report(report)

    if data.empty:
        return _finalize_report(report)

    cash_dividend = EventType.CASH_DIVIDEND.value
    stock_split = EventType.STOCK_SPLIT.value
    reverse_split = EventType.REVERSE_SPLIT.value

    for position, (_, row) in enumerate(data.iterrows()):

        event_type = row["event_type"]
        value = row.get("value")
        unit = row.get("value_unit")
        currency = row.get("currency")

        if event_type not in (
            cash_dividend,
            stock_split,
            reverse_split,
        ):
            continue

        if _is_missing(value):

            _add_issue(
                report,
                "error",
                "MISSING_EVENT_VALUE",
                "公司行為缺少必要事件數值。",
                "value",
                [position],
            )

            continue

        if event_type == cash_dividend:

            if value <= 0:

                _add_issue(
                    report,
                    "error",
                    "INVALID_DIVIDEND",
                    "現金股利必須大於零。",
                    "value",
                    [position],
                )

            if (
                _is_missing(unit)
                or unit != "currency_per_share"
                or _is_missing(currency)
            ):

                _add_issue(
                    report,
                    "error",
                    "INVALID_DIVIDEND_UNIT",
                    "現金股利缺少幣別或正確單位。",
                    rows=[position],
                )

        elif event_type == stock_split:

            if value <= 1:

                _add_issue(
                    report,
                    "error",
                    "INVALID_SPLIT_RATIO",
                    "股票分割比例必須大於 1。",
                    "value",
                    [position],
                )

        elif event_type == reverse_split:

            if not 0 < value < 1:

                _add_issue(
                    report,
                    "error",
                    "INVALID_REVERSE_SPLIT",
                    "反向股票分割比例必須介於 0 與 1。",
                    "value",
                    [position],
                )

        if event_type in (stock_split, reverse_split):

            if (
                _is_missing(unit)
                or unit != "new_shares_per_old_share"
            ):

                _add_issue(
                    report,
                    "error",
                    "INVALID_SPLIT_UNIT",
                    "無效的股票分割比例單位。",
                    "value_unit",
                    [position],
                )

    duplicate_rows = _positions(
        data.duplicated(
            subset=[
                "instrument_id",
                "event_type",
                "effective_date",
            ],
            keep=False,
        )
    )

    if duplicate_rows:

        _add_issue(
            report,
            "warning",
            "POSSIBLE_DUPLICATE_EVENT",
            "同一商品同日存在相同類型事件，需確認。",
            rows=duplicate_rows,
        )

    report["statistics"]["event_counts"] = (
        data["event_type"].value_counts().to_dict()
    )

    return _finalize_report(report)


# ==================================================
# 資料來源驗證
# ==================================================

def validate_provenance(
    provenance: dict,
) -> dict[str, Any]:
    """
    驗證資料來源及歷史資訊可取得性。

    Args:
        provenance: 符合 provenance Schema 的字典。

    Returns:
        dict: 資料來源驗證報告。

    @debug
    """

    report = _create_report("provenance", 1)

    if not _validate_record(
        provenance,
        "provenance",
        report,
    ):
        return _finalize_report(report)

    if provenance["schema_version"] != SCHEMA_VERSION:

        _add_issue(
            report,
            "error",
            "SCHEMA_VERSION_MISMATCH",
            "資料規格版本不相容。",
            "schema_version",
            [0],
        )

    for field in ("price_basis", "volume_unit"):

        if provenance[field] == "unknown":

            _add_issue(
                report,
                "warning",
                "UNKNOWN_PROVENANCE",
                f"{field} 尚未確認。",
                field,
                [0],
            )

    if _is_missing(provenance.get("available_at")):

        _add_issue(
            report,
            "warning",
            "UNKNOWN_AVAILABILITY",
            "無法確認歷史資訊可取得時間。",
            "available_at",
            [0],
        )

    return _finalize_report(report)


# ==================================================
# 完整市場資料集合驗證
# ==================================================

def validate_market_bundle(
    bundle: dict,
) -> dict[str, Any]:
    """
    驗證完整的標準化市場資料集合。

    Args:
        bundle: 包含以下資料的字典：
            instrument
            market_data
            corporate_actions
            provenance

            DevTool 可透過 $last 傳入適配器回傳結果。

    Returns:
        dict: 完整資料集合驗證報告。

    @debug
    """

    report = _create_report("market_bundle")

    if not isinstance(bundle, dict):

        _add_issue(
            report,
            "error",
            "INVALID_BUNDLE",
            "市場資料集合必須為字典。",
        )

        return _finalize_report(report)

    validators = {
        "instrument": validate_instrument,
        "market_data": validate_market_data,
        "corporate_actions": validate_corporate_actions,
        "provenance": validate_provenance,
    }

    report["components"] = {}

    for field, validator in validators.items():

        if field not in bundle:

            _add_issue(
                report,
                "error",
                "MISSING_COMPONENT",
                f"缺少資料集合成員：{field}",
                field,
            )

            continue

        result = validator(bundle[field])

        report["components"][field] = result

        if not result["valid"]:

            _add_issue(
                report,
                "error",
                "COMPONENT_FAILED",
                f"{field} 未通過驗證。",
                field,
            )

        if result["warning_count"]:

            _add_issue(
                report,
                "warning",
                "COMPONENT_WARNING",
                f"{field} 存在驗證警告。",
                field,
            )

    # 檢查不同資料集合成員之間的一致性。

    if not report["errors"]:

        instrument_id = bundle["instrument"]["instrument_id"]

        for field in ("market_data", "corporate_actions"):

            data = bundle[field]

            if data.empty:
                continue

            if not data["instrument_id"].eq(
                instrument_id
            ).all():

                _add_issue(
                    report,
                    "error",
                    "INSTRUMENT_MISMATCH",
                    f"{field} 的商品識別碼不一致。",
                    field,
                )

        report["statistics"]["market_data_rows"] = len(
            bundle["market_data"]
        )

        report["statistics"]["corporate_action_rows"] = len(
            bundle["corporate_actions"]
        )

    return _finalize_report(report)


# ==================================================
# 驗證模組資訊
# ==================================================

def get_validator_info() -> dict[str, Any]:
    """
    取得市場資料驗證模組資訊。

    Returns:
        dict: 模組版本、功能及限制。

    @debug
    """

    return {
        "module": "market_data_validator",
        "version": VALIDATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "provider_independent": True,
        "modifies_source_data": False,
        "requires_network": False,
        "requires_database": False,

        "supported_validations": [
            "instrument",
            "market_data",
            "corporate_action",
            "provenance",
            "market_bundle",
        ],

        "limitations": [
            "尚未整合市場交易日曆",
            "尚未驗證缺漏交易日",
            "尚未進行跨資料來源比對",
            "尚未驗證商品特定價格限制",
            "尚未驗證歷史資訊的實際公布時間",
            "尚未完整驗證所有公司行為類型",
            "通過驗證不代表資料符合時點回測要求",
        ],
    }