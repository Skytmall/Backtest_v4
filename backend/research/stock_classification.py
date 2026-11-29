
from __future__ import annotations

import numpy as np


GROUPS = {
    (True, True): "大幅趨勢型",
    (True, False): "大幅震盪型",
    (False, True): "緩慢趨勢型",
    (False, False): "狹幅震盪型",
}


def classify_stocks(records):
    rows = [dict(row) for row in records]

    valid = [
        row for row in rows
        if row.get("status") == "completed"
    ]

    if len(valid) < 2:
        raise ValueError("至少需要兩檔有效股票才能分類。")

    vol_cutoff = float(np.median([
        row["volatility"] for row in valid
    ]))

    er_cutoff = float(np.median([
        row["er"] for row in valid
    ]))

    for row in rows:
        if row.get("status") != "completed":
            row["group"] = "未分類"
            continue

        high_vol = row["volatility"] >= vol_cutoff
        high_er = row["er"] >= er_cutoff

        row["group"] = GROUPS[(high_vol, high_er)]

    return {
        "records": rows,
        "volatility_cutoff": vol_cutoff,
        "er_cutoff": er_cutoff,
        "valid_count": len(valid),
        "failed_count": len(rows) - len(valid),
    }
