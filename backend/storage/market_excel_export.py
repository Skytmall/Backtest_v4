"""Export stored market observations to Excel without recalculation."""

from datetime import date
from pathlib import Path

from backend.storage.market_database import (
    DEFAULT_FILENAME,
    list_batches,
    query_market_data,
    query_instrument,
    query_provenance,
)


def export_market_excel(
    destination,
    batch_id,
    filename=DEFAULT_FILENAME,
    interval=None,
    start_date=None,
    end_date=None,
):
    """Export an explicit batch and its provenance to XLSX."""

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    destination = Path(destination)

    if destination.suffix.lower() != ".xlsx":
        raise ValueError("Excel filename must end with .xlsx")

    if destination.exists():
        raise FileExistsError(destination)

    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None

    if start and end and start > end:
        raise ValueError("Start date is later than end date.")

    batches = list_batches(filename=filename)
    selected = batches.loc[batches["batch_id"] == batch_id]

    if len(selected) != 1:
        raise ValueError("Market batch not found.")

    batch = selected.iloc[0]

    instrument = query_instrument(batch_id, filename)
    provenance = query_provenance(batch_id, filename)

    data = query_market_data(
        instrument_id=batch["instrument_id"],
        source=batch["source"],
        filename=filename,
        batch_id=batch_id,
    )

    if interval:
        data = data.loc[data["interval"] == interval]

    data = data.copy()

    local_time = data["timestamp"].dt.tz_convert(
        instrument["timezone"]
    )

    data["local_date"] = local_time.dt.date

    if start:
        data = data.loc[data["local_date"] >= start]

    if end:
        data = data.loc[data["local_date"] <= end]

    data = data.sort_values(
        ["timestamp", "interval"]
    ).reset_index(drop=True)

    if data.empty:
        raise ValueError("No market data in selected range.")

    if len(data) > 1048575:
        raise ValueError("Excel worksheet row limit exceeded.")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "原始行情"

    headers = [
        "Symbol",
        "Date",
        "Open",
        "High",
        "Low",
        "Close",
        "Volume",
        "Timestamp_UTC",
        "Interval",
        "Instrument_ID",
        "Batch_ID",
    ]

    sheet.append(headers)

    for row in data.itertuples(index=False):
        sheet.append([
            str(instrument["symbol"]),
            row.local_date,
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
            row.timestamp.isoformat(),
            str(row.interval),
            str(row.instrument_id),
            str(batch_id),
        ])

        index = sheet.max_row
        sheet.cell(index, 2).number_format = "yyyy-mm-dd"

        for column in (1, 8, 9, 10, 11):
            sheet.cell(index, column).data_type = "s"

    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions

    widths = {
        "A": 14,
        "B": 14,
        "C": 16,
        "D": 16,
        "E": 16,
        "F": 16,
        "G": 19,
        "H": 36,
        "I": 12,
        "J": 22,
        "K": 40,
    }

    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    info = workbook.create_sheet("資料資訊")
    info.append(["Field", "Value"])

    metadata = {
        "database": filename,
        "batch_id": batch_id,
        "symbol": instrument["symbol"],
        "instrument_id": instrument["instrument_id"],
        "market": instrument["market"],
        "currency": instrument["currency"],
        "timezone": instrument["timezone"],
        "source": provenance["source"],
        "source_symbol": provenance["source_symbol"],
        "price_basis": provenance["price_basis"],
        "volume_unit": provenance["volume_unit"],
        "retrieved_at": provenance["retrieved_at"],
        "available_at": provenance.get("available_at"),
        "validation_status": batch["validation_status"],
        "interval_filter": interval or "all",
        "start_date": str(data["local_date"].min()),
        "end_date": str(data["local_date"].max()),
        "observations": len(data),
        "timestamp_basis": "UTC",
        "date_basis": "instrument local timezone",
        "price_transformation": "none",
        "calendar_validation": "not_revalidated_raw_batch",
        "missing_data_policy": "not_applied_raw_export",
    }

    for key, value in metadata.items():
        info.append([
            key,
            str(value) if value is not None else None,
        ])
        if value is not None:
            info.cell(info.max_row, 2).data_type = "s"

    info.column_dimensions["A"].width = 30
    info.column_dimensions["B"].width = 65
    info.freeze_panes = "A2"

    for target in (sheet, info):
        for cell in target[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                fill_type="solid",
                fgColor="25476A",
            )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with destination.open("xb") as stream:
        try:
            workbook.save(stream)
        except BaseException:
            stream.close()
            destination.unlink(missing_ok=True)
            raise

    workbook.close()

    return {
        "path": str(destination),
        "rows": len(data),
        "batch_id": batch_id,
    }
