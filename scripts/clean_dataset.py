"""Clean DataCo dataset: strip PII, deduplicate, normalize dates, and build daily demand."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

RAW_CSV = Path("data/raw/DataCoSupplyChainDataset.csv")
CLEANED_OUT = Path("data/processed/dataco_cleaned.csv.gz")
DEMAND_OUT = Path("data/processed/daily_demand.csv.gz")
MANIFEST_OUT = Path("data/processed/cleaning_manifest.json")

PII_COLUMNS = [
    "Customer Fname",
    "Customer Lname",
    "Customer Email",
    "Customer Password",
    "Customer Street",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_dataco(raw_path: Path = RAW_CSV) -> dict:
    if not raw_path.exists():
        raise FileNotFoundError(f"Dataset not found at {raw_path}")

    raw_hash = sha256_file(raw_path)
    df = pd.read_csv(raw_path, encoding="latin1", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    raw_rows = len(df)

    # Strip PII immediately
    cols_to_drop = [c for c in PII_COLUMNS if c in df.columns]
    if "Product Description" in df.columns:
        cols_to_drop.append("Product Description")
    df = df.drop(columns=cols_to_drop)

    # Deduplicate by Order Item Id
    df = df.drop_duplicates(subset=["Order Item Id"]).copy()

    # Normalize timestamps
    df["order_datetime"] = pd.to_datetime(df["order date (DateOrders)"], errors="coerce")
    df = df.dropna(subset=["order_datetime"]).copy()
    df["order_date"] = df["order_datetime"].dt.date

    # Anonymized customer code
    df["customer_code"] = "CUST-" + df["Customer Id"].astype(str)

    # Clean numeric types
    numeric_cols = [
        "Days for shipment (scheduled)",
        "Days for shipping (real)",
        "Order Item Quantity",
        "Order Item Product Price",
        "Order Item Discount",
        "Order Item Total",
        "Order Profit Per Order",
        "Product Price",
        "Latitude",
        "Longitude",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Exclude canceled orders from observed sales demand & delay outcome when shipping was canceled
    CLEANED_OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CLEANED_OUT, index=False, compression="gzip")

    # Build product-level daily observed sales (excluding CANCELED / SUSPECTED_FRAUD)
    valid_sales = df[~df["Order Status"].isin(["CANCELED", "SUSPECTED_FRAUD"])].copy()
    daily_demand = (
        valid_sales.groupby(
            ["Product Card Id", "Product Name", "Category Name", "order_date"], as_index=False
        )
        .agg(
            observed_quantity=("Order Item Quantity", "sum"),
            avg_unit_price=("Order Item Product Price", "mean"),
            total_sales=("Order Item Total", "sum"),
        )
        .sort_values(["Product Card Id", "order_date"])
    )
    daily_demand.to_csv(DEMAND_OUT, index=False, compression="gzip")

    manifest = {
        "raw_file": str(raw_path),
        "raw_sha256": raw_hash,
        "raw_rows": int(raw_rows),
        "cleaned_rows": int(len(df)),
        "dropped_pii_columns": cols_to_drop,
        "daily_demand_rows": int(len(daily_demand)),
        "cleaned_output": str(CLEANED_OUT),
        "daily_demand_output": str(DEMAND_OUT),
    }
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Cleaned {manifest['cleaned_rows']} rows -> {CLEANED_OUT}")
    print(f"Daily demand series rows: {manifest['daily_demand_rows']} -> {DEMAND_OUT}")
    return manifest


if __name__ == "__main__":
    clean_dataco()
