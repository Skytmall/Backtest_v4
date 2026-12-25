"""
統一市場資料庫（Market Database）。

負責標準化市場資料的永久儲存、版本保存及查詢。

不依賴特定資料供應商，不修改原始市場行情。
"""

from __future__ import annotations
import sys

import hashlib
import json
import sqlite3
import uuid

from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.market.schema import SCHEMA_VERSION, get_schema
from backend.market.validator import validate_market_bundle


DATABASE_VERSION = "2.0.0"
DEFAULT_FILENAME = "Market_v2.db"

DATA_DIRECTORY = (
    (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[2]
    ) / "data" 
)


# ==================================================
# 資料庫基本操作
# ==================================================

def _now() -> str:
    """取得目前 UTC 時間。"""

    return datetime.now(timezone.utc).isoformat()


def _get_path(filename: str) -> Path:
    """取得資料庫路徑，限制於 data 目錄內。"""

    if not isinstance(filename, str) or not filename:
        raise ValueError("Invalid database filename.")

    if Path(filename).name != filename:
        raise ValueError("Only filenames are allowed.")

    if not filename.lower().endswith(".db"):
        raise ValueError("Database filename must end with .db.")

    return DATA_DIRECTORY / filename


@contextmanager
def _connect(filename: str, create: bool = False):
    """建立資料庫連線及管理交易。"""

    path = _get_path(filename)

    if create:
        DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)

    elif not path.is_file():
        raise FileNotFoundError(str(path))

    mode = "rwc" if create else "rw"

    connection = sqlite3.connect(
        f"{path.resolve().as_uri()}?mode={mode}",
        uri=True,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row

    try:

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        yield connection

        connection.commit()

    except BaseException:

        connection.rollback()
        raise

    finally:

        connection.close()


# ==================================================
# JSON 序列化
# ==================================================

def _serialize(value: Any) -> Any:
    """將資料轉換為可安全保存的 JSON 型態。"""

    if value is None or value is pd.NA or value is pd.NaT:
        return None

    if isinstance(value, dict):
        return {
            str(key): _serialize(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            _serialize(item)
            for item in value
        ]

    if isinstance(value, pd.DataFrame):
        return _serialize(
            value.to_dict(orient="records")
        )

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, np.generic):
        return _serialize(value.item())

    if isinstance(value, float) and np.isnan(value):
        return None

    return value


def _to_json(value: Any) -> str:
    """產生標準化 JSON。"""

    return json.dumps(
        _serialize(value),
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    )


def _utc_timestamp(value: Any) -> str:
    """將包含時區的時間轉換為 UTC。"""

    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must include timezone.")

    return timestamp.tz_convert("UTC").isoformat(
        timespec="microseconds"
    )


# ==================================================
# 資料庫結構
# ==================================================

_TABLE_DEFINITIONS = (

    """
    CREATE TABLE properties (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,

    """
    CREATE TABLE batches (
        batch_id TEXT PRIMARY KEY,
        content_hash TEXT NOT NULL UNIQUE,
        instrument_id TEXT NOT NULL,
        source TEXT NOT NULL,
        retrieved_at TEXT NOT NULL,
        saved_at TEXT NOT NULL,
        schema_version TEXT NOT NULL,
        validation_status TEXT NOT NULL
    )
    """,

    """
    CREATE TABLE instruments (
        batch_id TEXT PRIMARY KEY,
        instrument_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        name TEXT,
        market TEXT NOT NULL,
        asset_type TEXT NOT NULL,
        currency TEXT NOT NULL,
        timezone TEXT NOT NULL,

        FOREIGN KEY (batch_id)
            REFERENCES batches(batch_id)
    )
    """,

    """
    CREATE TABLE market_data (
        batch_id TEXT NOT NULL,
        instrument_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        open REAL NOT NULL,
        high REAL NOT NULL,
        low REAL NOT NULL,
        close REAL NOT NULL,
        volume REAL NOT NULL,
        interval TEXT NOT NULL,

        PRIMARY KEY (
            batch_id,
            instrument_id,
            timestamp,
            interval
        ),

        FOREIGN KEY (batch_id)
            REFERENCES batches(batch_id)
    )
    """,

    """
    CREATE TABLE corporate_actions (
        event_id TEXT PRIMARY KEY,
        batch_id TEXT NOT NULL,
        instrument_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        announced_at TEXT,
        effective_date TEXT NOT NULL,
        value REAL,
        value_unit TEXT,
        currency TEXT,

        FOREIGN KEY (batch_id)
            REFERENCES batches(batch_id)
    )
    """,

    """
    CREATE TABLE provenance (
        batch_id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        source_symbol TEXT NOT NULL,
        retrieved_at TEXT NOT NULL,
        available_at TEXT,
        price_basis TEXT NOT NULL,
        volume_unit TEXT NOT NULL,
        schema_version TEXT NOT NULL,

        FOREIGN KEY (batch_id)
            REFERENCES batches(batch_id)
    )
    """,

    """
    CREATE TABLE validation_records (
        validation_id TEXT PRIMARY KEY,
        batch_id TEXT NOT NULL,
        validator_version TEXT NOT NULL,
        validated_at TEXT NOT NULL,
        status TEXT NOT NULL,
        report TEXT NOT NULL,

        FOREIGN KEY (batch_id)
            REFERENCES batches(batch_id)
    )
    """,

    """
    CREATE INDEX idx_market_instrument
    ON market_data (
        instrument_id,
        interval,
        timestamp
    )
    """,

    """
    CREATE INDEX idx_action_instrument
    ON corporate_actions (
        instrument_id,
        effective_date
    )
    """,

    """
    CREATE INDEX idx_batches_instrument
    ON batches (
        instrument_id,
        source,
        retrieved_at
    )
    """,

)


def _read_properties(connection) -> dict:
    """讀取資料包屬性。"""

    rows = connection.execute(
        "SELECT key, value FROM properties"
    ).fetchall()

    return {
        row["key"]: json.loads(row["value"])
        for row in rows
    }


def _check_package(connection) -> None:
    """確認資料庫版本及資料包類型相容。"""

    properties = _read_properties(connection)

    if properties.get("package_type") != "market_v2":
        raise ValueError("Incompatible package type.")

    if properties.get("database_version") != DATABASE_VERSION:
        raise ValueError("Incompatible database version.")

    if properties.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Incompatible schema version.")


# ==================================================
# 資料包管理
# ==================================================

def create_package(
    filename: str = DEFAULT_FILENAME,
) -> str:
    """
    建立新版市場資料包。

    Args:
        filename: 資料庫名稱，例如 Market_v2.db。

    Returns:
        str: 資料庫完整路徑。

    @debug
    """

    with _connect(filename, create=True) as connection:

        existing_tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        if existing_tables:

            _check_package(connection)

        else:

            for statement in _TABLE_DEFINITIONS:
                connection.execute(statement)

            properties = {
                "package_id": str(uuid.uuid4()),
                "package_type": "market_v2",
                "database_version": DATABASE_VERSION,
                "schema_version": SCHEMA_VERSION,
                "created_at": _now(),
                "storage_engine": "sqlite",
                "provider_independent": True,
                "version_policy": "append_only_batches",
            }

            connection.executemany(
                """
                INSERT INTO properties (key, value)
                VALUES (?, ?)
                """,
                [
                    (key, _to_json(value))
                    for key, value in properties.items()
                ],
            )

    return str(_get_path(filename).resolve())


def get_properties(
    filename: str = DEFAULT_FILENAME,
) -> dict:
    """
    取得資料包屬性。

    Args:
        filename: 資料庫名稱。

    Returns:
        dict: 資料包屬性資訊。

    @debug
    """

    with _connect(filename) as connection:

        _check_package(connection)

        return _read_properties(connection)


# ==================================================
# 商品識別資料儲存
# ==================================================

def _save_instrument(
    connection,
    batch_id: str,
    instrument: dict,
) -> None:
    """保存該批次的商品識別資訊。"""

    connection.execute(
        """
        INSERT INTO instruments (
            batch_id,
            instrument_id,
            symbol,
            name,
            market,
            asset_type,
            currency,
            timezone
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            instrument["instrument_id"],
            instrument["symbol"],
            instrument.get("name"),
            instrument["market"],
            instrument["asset_type"],
            instrument["currency"],
            instrument["timezone"],
        ),
    )


# ==================================================
# 市場行情儲存
# ==================================================

def _save_prices(
    connection,
    batch_id: str,
    data: pd.DataFrame,
) -> int:
    """保存標準化市場行情。"""

    rows = []

    for row in data.itertuples(index=False):

        rows.append((
            batch_id,
            row.instrument_id,
            _utc_timestamp(row.timestamp),
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
            row.interval,
        ))

    connection.executemany(
        """
        INSERT INTO market_data (
            batch_id,
            instrument_id,
            timestamp,
            open,
            high,
            low,
            close,
            volume,
            interval
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )

    return len(rows)


# ==================================================
# 公司行為儲存
# ==================================================

def _save_actions(
    connection,
    batch_id: str,
    data: pd.DataFrame,
) -> int:
    """保存標準化公司行為。"""

    rows = []

    for record in data.to_dict(orient="records"):

        record = _serialize(record)

        announced_at = record.get("announced_at")

        if announced_at is not None:
            announced_at = _utc_timestamp(announced_at)

        rows.append((
            str(uuid.uuid4()),
            batch_id,
            record["instrument_id"],
            record["event_type"],
            announced_at,
            record["effective_date"],
            record.get("value"),
            record.get("value_unit"),
            record.get("currency"),
        ))

    connection.executemany(
        """
        INSERT INTO corporate_actions (
            event_id,
            batch_id,
            instrument_id,
            event_type,
            announced_at,
            effective_date,
            value,
            value_unit,
            currency
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )

    return len(rows)


# ==================================================
# 資料來源儲存
# ==================================================

def _save_provenance(
    connection,
    batch_id: str,
    provenance: dict,
) -> None:
    """保存資料來源及時間資訊。"""

    available_at = provenance.get("available_at")

    if available_at is not None:
        available_at = _utc_timestamp(available_at)

    connection.execute(
        """
        INSERT INTO provenance (
            batch_id,
            source,
            source_symbol,
            retrieved_at,
            available_at,
            price_basis,
            volume_unit,
            schema_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            provenance["source"],
            provenance["source_symbol"],
            _utc_timestamp(provenance["retrieved_at"]),
            available_at,
            provenance["price_basis"],
            provenance["volume_unit"],
            provenance["schema_version"],
        ),
    )


# ==================================================
# 驗證報告儲存
# ==================================================

def _save_validation(
    connection,
    batch_id: str,
    report: dict,
) -> None:
    """保存資料品質驗證報告。"""

    connection.execute(
        """
        INSERT INTO validation_records (
            validation_id,
            batch_id,
            validator_version,
            validated_at,
            status,
            report
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            batch_id,
            report["validator_version"],
            report["validated_at"],
            report["status"],
            _to_json(report),
        ),
    )


# ==================================================
# 完整市場資料集合儲存
# ==================================================

def save_market_bundle(
    bundle: dict,
    filename: str = DEFAULT_FILENAME,
    allow_warnings: bool = True,
) -> dict[str, Any]:
    """
    驗證並保存完整市場資料集合。

    相同內容及來源資訊的批次不重複儲存。
    不同下載時間的資料將保存為獨立版本。

    Args:
        bundle: Adapter 回傳的標準化市場資料集合。
        filename: 資料庫名稱。
        allow_warnings: 是否允許儲存含警告的資料。

    Returns:
        dict: 批次識別碼、儲存筆數及驗證狀態。

    Raises:
        ValueError: 資料未通過驗證。

    @debug
    """

    report = validate_market_bundle(bundle)

    if not report["valid"]:

        raise ValueError(
            f"Market bundle validation failed: "
            f"{_to_json(report)}"
        )

    if report["warning_count"] and not allow_warnings:

        raise ValueError(
            "Validation warnings are not allowed."
        )

    instrument = bundle["instrument"]
    provenance = bundle["provenance"]

    content_hash = hashlib.sha256(
        _to_json(bundle).encode("utf-8")
    ).hexdigest()

    with _connect(filename) as connection:

        _check_package(connection)

        existing = connection.execute(
            """
            SELECT batch_id
            FROM batches
            WHERE content_hash = ?
            """,
            (content_hash,),
        ).fetchone()

        if existing:

            return {
                "status": "duplicate",
                "batch_id": existing["batch_id"],
                "market_data_inserted": 0,
                "corporate_actions_inserted": 0,
                "validation_status": report["status"],
            }

        batch_id = str(uuid.uuid4())

        connection.execute(
            """
            INSERT INTO batches (
                batch_id,
                content_hash,
                instrument_id,
                source,
                retrieved_at,
                saved_at,
                schema_version,
                validation_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                content_hash,
                instrument["instrument_id"],
                provenance["source"],
                _utc_timestamp(
                    provenance["retrieved_at"]
                ),
                _now(),
                SCHEMA_VERSION,
                report["status"],
            ),
        )

        _save_instrument(
            connection,
            batch_id,
            instrument,
        )

        price_count = _save_prices(
            connection,
            batch_id,
            bundle["market_data"],
        )

        action_count = _save_actions(
            connection,
            batch_id,
            bundle["corporate_actions"],
        )

        _save_provenance(
            connection,
            batch_id,
            provenance,
        )

        _save_validation(
            connection,
            batch_id,
            report,
        )

    return {
        "status": "saved",
        "batch_id": batch_id,
        "instrument_id": instrument["instrument_id"],
        "source": provenance["source"],
        "market_data_inserted": price_count,
        "corporate_actions_inserted": action_count,
        "validation_status": report["status"],
        "warning_count": report["warning_count"],
    }


# ==================================================
# 資料批次查詢
# ==================================================

def list_batches(
    filename: str = DEFAULT_FILENAME,
    instrument_id: str | None = None,
    source: str | None = None,
) -> pd.DataFrame:
    """
    列出已保存的市場資料批次。

    Args:
        filename: 資料庫名稱。
        instrument_id: 商品識別碼，例如 TWSE:2330。
        source: 資料來源，例如 yfinance。

    Returns:
        pd.DataFrame: 資料批次列表。

    @debug
    """

    sql = "SELECT * FROM batches WHERE 1 = 1"

    arguments = []

    if instrument_id is not None:

        sql += " AND instrument_id = ?"
        arguments.append(instrument_id)

    if source is not None:

        sql += " AND source = ?"
        arguments.append(source)

    sql += " ORDER BY retrieved_at DESC, saved_at DESC"

    with _connect(filename) as connection:

        _check_package(connection)

        return pd.read_sql_query(
            sql,
            connection,
            params=arguments,
        )


def _resolve_batch(
    connection,
    instrument_id: str,
    source: str,
    batch_id: str | None,
) -> str:
    """定位指定批次或最近取得的資料批次。"""

    if batch_id is not None:

        row = connection.execute(
            """
            SELECT batch_id
            FROM batches
            WHERE batch_id = ?
              AND instrument_id = ?
              AND source = ?
            """,
            (batch_id, instrument_id, source),
        ).fetchone()

    else:

        row = connection.execute(
            """
            SELECT batch_id
            FROM batches
            WHERE instrument_id = ?
              AND source = ?
            ORDER BY retrieved_at DESC,
                     saved_at DESC,
                     batch_id DESC
            LIMIT 1
            """,
            (instrument_id, source),
        ).fetchone()

    if row is None:
        raise ValueError("Matching batch not found.")

    return row["batch_id"]


# ==================================================
# 市場行情查詢
# ==================================================

def query_market_data(
    instrument_id: str,
    source: str,
    filename: str = DEFAULT_FILENAME,
    batch_id: str | None = None,
) -> pd.DataFrame:
    """
    查詢指定批次的市場行情。

    未指定批次時，讀取最近取得的資料批次。
    此查詢不具備歷史時點資訊限制。

    Args:
        instrument_id: 商品識別碼。
        source: 資料供應商。
        filename: 資料庫名稱。
        batch_id: 指定歷史資料版本。

    Returns:
        pd.DataFrame: 標準化市場行情。

    @debug
    """

    with _connect(filename) as connection:

        _check_package(connection)

        selected_batch = _resolve_batch(
            connection,
            instrument_id,
            source,
            batch_id,
        )

        data = pd.read_sql_query(
            """
            SELECT
                instrument_id,
                timestamp,
                open,
                high,
                low,
                close,
                volume,
                interval
            FROM market_data
            WHERE batch_id = ?
            ORDER BY timestamp, interval
            """,
            connection,
            params=(selected_batch,),
        )

    data["timestamp"] = pd.to_datetime(
        data["timestamp"],
        utc=True,
    )

    return data


# ==================================================
# 公司行為查詢
# ==================================================

def query_corporate_actions(
    instrument_id: str,
    source: str,
    filename: str = DEFAULT_FILENAME,
    batch_id: str | None = None,
) -> pd.DataFrame:
    """
    查詢指定批次的公司行為。

    Args:
        instrument_id: 商品識別碼。
        source: 資料供應商。
        filename: 資料庫名稱。
        batch_id: 指定資料版本。

    Returns:
        pd.DataFrame: 公司行為資料。

    @debug
    """

    with _connect(filename) as connection:

        _check_package(connection)

        selected_batch = _resolve_batch(
            connection,
            instrument_id,
            source,
            batch_id,
        )

        data = pd.read_sql_query(
            """
            SELECT
                instrument_id,
                event_type,
                announced_at,
                effective_date,
                value,
                value_unit,
                currency
            FROM corporate_actions
            WHERE batch_id = ?
            ORDER BY effective_date, event_type
            """,
            connection,
            params=(selected_batch,),
        )

    data["effective_date"] = pd.to_datetime(
        data["effective_date"]
    ).dt.date

    data["announced_at"] = pd.to_datetime(
        data["announced_at"],
        utc=True,
    )

    return data


# ==================================================
# 資料來源查詢
# ==================================================

def query_provenance(
    batch_id: str,
    filename: str = DEFAULT_FILENAME,
) -> dict:
    """
    查詢指定批次的資料來源資訊。

    Args:
        batch_id: 資料批次識別碼。
        filename: 資料庫名稱。

    Returns:
        dict: 資料來源資訊。

    @debug
    """

    with _connect(filename) as connection:

        _check_package(connection)

        row = connection.execute(
            """
            SELECT *
            FROM provenance
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()

    if row is None:
        raise ValueError("Batch provenance not found.")

    return {
        field: row[field]
        for field in get_schema("provenance")
    }


# ==================================================
# 驗證報告查詢
# ==================================================

def query_validation(
    batch_id: str,
    filename: str = DEFAULT_FILENAME,
) -> dict:
    """
    取得指定資料批次的驗證報告。

    Args:
        batch_id: 資料批次識別碼。
        filename: 資料庫名稱。

    Returns:
        dict: 原始資料品質驗證報告。

    @debug
    """

    with _connect(filename) as connection:

        _check_package(connection)

        row = connection.execute(
            """
            SELECT report
            FROM validation_records
            WHERE batch_id = ?
            ORDER BY validated_at DESC
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()

    if row is None:
        raise ValueError("Validation report not found.")

    return json.loads(row["report"])


# ==================================================
# 資料庫統計
# ==================================================

def get_database_statistics(
    filename: str = DEFAULT_FILENAME,
) -> dict:
    """
    取得資料庫各資料表的紀錄數量。

    Args:
        filename: 資料庫名稱。

    Returns:
        dict: 資料庫統計資訊。

    @debug
    """

    tables = (
        "batches",
        "instruments",
        "market_data",
        "corporate_actions",
        "provenance",
        "validation_records",
    )

    statistics = {}

    with _connect(filename) as connection:

        _check_package(connection)

        for table in tables:

            row = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()

            statistics[table] = row[0]

        statistics["unique_instruments"] = (
            connection.execute(
                """
                SELECT COUNT(DISTINCT instrument_id)
                FROM instruments
                """
            ).fetchone()[0]
        )

    statistics["file_size_bytes"] = (
        _get_path(filename).stat().st_size
    )

    statistics["database_version"] = DATABASE_VERSION

    return statistics


# ==================================================
# 資料庫模組資訊
# ==================================================

def get_database_info() -> dict[str, Any]:
    """
    取得市場資料庫模組資訊。

    Returns:
        dict: 資料庫功能、版本及限制。

    @debug
    """

    return {
        "module": "market_database",
        "database_version": DATABASE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "storage_engine": "sqlite",
        "default_filename": DEFAULT_FILENAME,
        "provider_independent": True,
        "supports_multiple_sources": True,
        "supports_data_versions": True,
        "supports_atomic_transactions": True,
        "supports_validation_records": True,
        "modifies_source_prices": False,
        "storage_policy": "append_only_batches",
        "limitations": [
            "尚未實作增量資料合併",
            "尚未實作資料庫版本遷移",
            "尚未實作歷史時點資訊限制",
            "尚未實作跨資料來源整合",
            "尚未實作商品代號歷史變更管理",
            "不同下載批次可能包含相同行情",
        ],
    }


def query_instrument(
    batch_id: str,
    filename: str = DEFAULT_FILENAME,
) -> dict:
    """Return instrument metadata for an explicit market batch."""

    with _connect(filename) as connection:
        _check_package(connection)

        row = connection.execute(
            "SELECT * FROM instruments WHERE batch_id = ?",
            (batch_id,),
        ).fetchone()

    if row is None:
        raise ValueError("Batch instrument not found.")

    return dict(row)
