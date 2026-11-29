import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from openpyxl import load_workbook

from backend.storage.market_excel_export import (
    export_market_excel,
)


class TestMarketExcelExport(unittest.TestCase):

    def test_export(self):

        batches = pd.DataFrame([{
            "batch_id": "test_batch",
            "instrument_id": "TWSE:0050",
            "source": "test",
            "validation_status": "passed",
        }])

        instrument = {
            "symbol": "0050",
            "instrument_id": "TWSE:0050",
            "timezone": "Asia/Taipei",
            "market": "TWSE",
            "currency": "TWD",
        }

        provenance = {
            "source": "test",
            "source_symbol": "0050.TW",
            "price_basis": "raw",
            "volume_unit": "shares",
            "retrieved_at": "2026-01-05T00:00:00+00:00",
        }

        data = pd.DataFrame({
            "instrument_id": ["TWSE:0050"] * 2,
            "timestamp": pd.to_datetime([
                "2026-01-01T16:00:00Z",
                "2026-01-04T16:00:00Z",
            ], utc=True),
            "open": [100.25, 101.5],
            "high": [102.0, 103.0],
            "low": [99.0, 100.0],
            "close": [101.25, 102.5],
            "volume": [100000, 120000],
            "interval": ["1d", "1d"],
        })

        module = "backend.storage.market_excel_export"

        with tempfile.TemporaryDirectory() as folder:

            target = Path(folder) / "market.xlsx"

            with (
                patch(module + ".list_batches", return_value=batches),
                patch(module + ".query_instrument", return_value=instrument),
                patch(module + ".query_provenance", return_value=provenance),
                patch(module + ".query_market_data", return_value=data),
            ):

                result = export_market_excel(
                    target,
                    "test_batch",
                    interval="1d",
                    start_date="2026-01-02",
                    end_date="2026-01-02",
                )

                self.assertEqual(result["rows"], 1)

                book = load_workbook(target)
                sheet = book["原始行情"]

                self.assertEqual(sheet.max_row, 2)
                self.assertEqual(sheet["A2"].value, "0050")

                self.assertEqual(
                    sheet["B2"].value.date().isoformat(),
                    "2026-01-02",
                )

                self.assertEqual(sheet["C2"].value, 100.25)
                self.assertEqual(sheet["F2"].value, 101.25)
                self.assertEqual(sheet["G2"].value, 100000)

                self.assertEqual(
                    sheet["H2"].value,
                    "2026-01-01T16:00:00+00:00",
                )

                self.assertIn("資料資訊", book.sheetnames)

                book.close()

                with self.assertRaises(FileExistsError):
                    export_market_excel(target, "test_batch")

                with self.assertRaises(ValueError):
                    export_market_excel(
                        Path(folder) / "empty.xlsx",
                        "test_batch",
                        start_date="2027-01-01",
                    )


if __name__ == "__main__":
    unittest.main()