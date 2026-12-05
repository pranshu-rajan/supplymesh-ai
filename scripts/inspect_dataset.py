"""Inspect raw DataCo SMART Supply Chain dataset and emit summary diagnostics."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RAW_CSV = Path("data/raw/DataCoSupplyChainDataset.csv")
OUT_JSON = Path("data/processed/inspection_report.json")


def inspect_dataset(raw_path: Path = RAW_CSV, out_path: Path = OUT_JSON) -> dict:
    if not raw_path.exists():
        raise FileNotFoundError(f"Dataset not found at {raw_path}")

    df = pd.read_csv(raw_path, encoding="latin1", low_memory=False)
    df.columns = [c.strip() for c in df.columns]

    order_dates = pd.to_datetime(df["order date (DateOrders)"], errors="coerce")
    missing_counts = {
        col: int(cnt) for col, cnt in df.isna().sum().items() if int(cnt) > 0
    }

    delivery_crosstab = {}
    if "Delivery Status" in df.columns and "Late_delivery_risk" in df.columns:
        ct = pd.crosstab(df["Delivery Status"], df["Late_delivery_risk"])
        delivery_crosstab = {
            str(idx): {str(col): int(val) for col, val in row.items()}
            for idx, row in ct.iterrows()
        }

    report = {
        "file_path": str(raw_path),
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": list(df.columns),
        "duplicate_rows": int(df.duplicated().sum()),
        "duplicate_order_item_ids": int(df["Order Item Id"].duplicated().sum()),
        "unique_orders": int(df["Order Id"].nunique()),
        "unique_products": int(df["Product Card Id"].nunique()),
        "unique_categories": int(df["Category Id"].nunique()),
        "order_date_min": str(order_dates.min()),
        "order_date_max": str(order_dates.max()),
        "missing_values": missing_counts,
        "delivery_status_vs_late_risk": delivery_crosstab,
        "shipping_modes": {
            str(k): int(v) for k, v in df["Shipping Mode"].value_counts().items()
        },
        "order_statuses": {
            str(k): int(v) for k, v in df["Order Status"].value_counts().items()
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Inspected {report['rows']} rows x {report['columns']} columns.")
    print(f"Date range: {report['order_date_min']} -> {report['order_date_max']}")
    print(f"Unique orders: {report['unique_orders']}, Unique products: {report['unique_products']}")
    print(f"Saved report to {out_path}")
    return report


if __name__ == "__main__":
    inspect_dataset()
