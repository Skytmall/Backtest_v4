"""
Batch Merger

整合不同下載批次的市場行情。

負責：
    1. 跨批次資料整合。
    2. 重疊資料處理。
    3. 資料版本選擇。
    4. 批次來源保留。

不負責：
    1. 資料下載。
    2. 資料庫操作。
    3. 缺漏資料補值。
    4. 歷史資訊可取得時間判定。
"""

from __future__ import annotations

from typing import Any

import pandas as pd


MERGER_VERSION = "1.0.0"

SUPPORTED_POLICIES = (
    "latest",
    "earliest",
)

REQUIRED_COLUMNS = (
    "instrument_id",
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "interval",
)


# ==================================================
# 時間格式處理
# ==================================================

def _normalize_timestamp(value: Any) -> pd.Timestamp:
    """將具有時區資訊的時間轉換為 UTC。"""

    timestamp = pd.Timestamp(value)

    if pd.isna(timestamp):
        raise ValueError("Invalid timestamp.")

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must include timezone.")

    return timestamp.tz_convert("UTC")


# ==================================================
# 批次資料處理
# ==================================================

def _prepare_batch(
    batch: dict,
) -> tuple[pd.DataFrame, dict]:
    """檢查批次結構並建立獨立資料副本。"""

    batch_id = batch["batch_id"]
    provenance = batch["provenance"]
    data = batch["market_data"]

    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("Invalid batch ID.")

    if not isinstance(data, pd.DataFrame):
        raise TypeError("Market data must be a DataFrame.")

    if data.empty:
        raise ValueError(f"Empty market data: {batch_id}")

    if data.columns.duplicated().any():
        raise ValueError("Duplicate column names.")

    for column in REQUIRED_COLUMNS:

        if column not in data.columns:
            raise ValueError(f"Missing column: {column}")

    data = data.loc[:, list(REQUIRED_COLUMNS)].copy()

    for column in ("instrument_id", "interval"):

        if data[column].isna().any():
            raise ValueError(f"Missing value in {column}.")

        if data[column].nunique() != 1:
            raise ValueError(
                f"Multiple values in {column}."
            )

    data["timestamp"] = data["timestamp"].map(
        _normalize_timestamp
    )

    if data["timestamp"].duplicated().any():
        raise ValueError(
            f"Duplicate timestamps in batch: {batch_id}"
        )

    retrieved_at = _normalize_timestamp(
        provenance["retrieved_at"]
    )

    identity = {
        "instrument_id": data["instrument_id"].iloc[0],
        "interval": data["interval"].iloc[0],
        "source": provenance["source"],
        "source_symbol": provenance["source_symbol"],
        "price_basis": provenance["price_basis"],
        "volume_unit": provenance["volume_unit"],
        "schema_version": provenance["schema_version"],
    }

    for key, value in identity.items():

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Invalid batch identity: {key}"
            )

    data["batch_id"] = batch_id
    data["retrieved_at"] = retrieved_at
    data["source"] = identity["source"]
    data["price_basis"] = identity["price_basis"]
    data["volume_unit"] = identity["volume_unit"]

    return data, identity


# ==================================================
# 批次相容性檢查
# ==================================================

def _check_compatibility(
    reference: dict,
    candidate: dict,
) -> None:
    """禁止整合具有不同資料基準的批次。"""

    for key, value in reference.items():

        if candidate[key] != value:

            raise ValueError(
                f"Incompatible batches: {key}. "
                f"{value} != {candidate[key]}"
            )


# ==================================================
# 市場行情整合
# ==================================================

def merge_batches(
    batches: list[dict],
    policy: str = "latest",
) -> dict[str, Any]:
    """
    整合多個市場行情批次。

    Args:
        batches:
            每個批次必須包含：
                batch_id
                market_data
                provenance

        policy:
            latest 或 earliest。

    Returns:
        dict:
            整合後行情、資料識別及統計資訊。

    @debug
    """

    if policy not in SUPPORTED_POLICIES:
        raise ValueError(
            f"Unsupported merge policy: {policy}"
        )

    if not isinstance(batches, list):
        raise TypeError("Batches must be a list.")

    if not batches:
        raise ValueError("No batches provided.")

    frames = []
    batch_ids = set()
    reference = None

    for batch in batches:

        frame, identity = _prepare_batch(batch)

        batch_id = batch["batch_id"]

        if batch_id in batch_ids:
            raise ValueError(
                f"Duplicate batch ID: {batch_id}"
            )

        batch_ids.add(batch_id)

        if reference is None:
            reference = identity

        else:
            _check_compatibility(
                reference,
                identity,
            )

        frames.append(frame)

    if len(frames) > 1:

        for key in ("price_basis", "volume_unit"):

            if reference[key] == "unknown":
                raise ValueError(
                    f"Cannot merge batches with unknown {key}."
                )

    combined = pd.concat(
        frames,
        ignore_index=True,
    )

    total_rows = len(combined)

    combined = combined.sort_values(
        by=[
            "timestamp",
            "retrieved_at",
            "batch_id",
        ],
        ascending=[
            True,
            policy == "earliest",
            True,
        ],
    )

    merged = combined.drop_duplicates(
        subset=[
            "instrument_id",
            "timestamp",
            "interval",
        ],
        keep="first",
    )

    merged = merged.sort_values(
        "timestamp"
    ).reset_index(drop=True)

    used_batches = sorted(
        merged["batch_id"].unique().tolist()
    )

    return {
        "status": "merged",
        "policy": policy,
        "identity": reference,

        "market_data": merged,

        "statistics": {
            "input_batches": len(batches),
            "used_batches": len(used_batches),
            "input_rows": total_rows,
            "output_rows": len(merged),
            "overlapping_rows": (
                total_rows - len(merged)
            ),
            "coverage_start": (
                merged["timestamp"].min().isoformat()
            ),
            "coverage_end": (
                merged["timestamp"].max().isoformat()
            ),
        },

        "input_batch_ids": sorted(batch_ids),
        "used_batch_ids": used_batches,
    }


# ==================================================
# 模組資訊
# ==================================================

def get_merger_info() -> dict[str, Any]:
    """
    取得批次整合器資訊。

    @debug
    """

    return {
        "module": "batch_merger",
        "version": MERGER_VERSION,

        "supported_policies": list(
            SUPPORTED_POLICIES
        ),

        "supported_features": [
            "multiple_batches",
            "overlapping_batches",
            "discontinuous_batches",
            "version_selection",
            "compatibility_check",
            "batch_traceability",
            "timezone_normalization",
        ],

        "limitations": [
            "尚未整合公司行為",
            "不執行缺漏資料補值",
            "不判定歷史資訊可取得時間",
            "不修改原始資料庫",
        ],
    }