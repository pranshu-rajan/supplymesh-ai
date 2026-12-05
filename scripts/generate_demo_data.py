"""Generate deterministic curated demo bundle from cleaned DataCo + synthetic operational data."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

CLEANED_PATH = Path("data/processed/dataco_cleaned.csv.gz")
DEMAND_PATH = Path("data/processed/daily_demand.csv.gz")
OUT_PATH = Path("data/synthetic/demo_seed_bundle.json")
SEED = 42


def build_demo_bundle(
    max_orders: int = 5000,
    cleaned_path: Path = CLEANED_PATH,
    demand_path: Path = DEMAND_PATH,
    out_path: Path = OUT_PATH,
) -> dict:
    rng = random.Random(SEED)
    np_rng = np.random.default_rng(SEED)

    if not cleaned_path.exists() or not demand_path.exists():
        raise FileNotFoundError("Run scripts/clean_dataset.py before generate_demo_data.py")

    df = pd.read_csv(cleaned_path, low_memory=False)
    demand_df = pd.read_csv(demand_path, low_memory=False)

    # 1. Categories & Products (all 118 cleaned products from DataCo)
    prod_df = (
        df.groupby("Product Card Id", as_index=False)
        .agg(
            name=("Product Name", "first"),
            category=("Category Name", "first"),
            price=("Product Price", "median"),
        )
        .sort_values("Product Card Id")
    )

    categories = sorted(prod_df["category"].dropna().unique().tolist())
    products = []
    for _, row in prod_df.iterrows():
        price = round(float(row["price"]) if pd.notna(row["price"]) else 49.99, 2)
        cost_ratio = float(np_rng.uniform(0.55, 0.72))
        products.append(
            {
                "sku": f"SKU-{int(row['Product Card Id'])}",
                "name": str(row["name"])[:200],
                "category": str(row["category"])[:120],
                "unit_price": price,
                "unit_cost": round(price * cost_ratio, 2),
                "weight_kg": round(float(np_rng.uniform(0.4, 8.5)), 3),
                "volume_m3": round(float(np_rng.uniform(0.005, 0.08)), 4),
                "reorder_level": int(np_rng.integers(15, 45)),
                "data_source": "historical_public",
            }
        )

    # 2. Five synthetic regional warehouses
    warehouses = [
        {
            "warehouse_code": "WH-NYC",
            "name": "North America East Hub",
            "city": "Newark",
            "country": "United States",
            "latitude": 40.7357,
            "longitude": -74.1724,
            "storage_capacity_m3": 5000.0,
            "data_source": "synthetic",
        },
        {
            "warehouse_code": "WH-LAX",
            "name": "North America West Hub",
            "city": "Los Angeles",
            "country": "United States",
            "latitude": 34.0522,
            "longitude": -118.2437,
            "storage_capacity_m3": 4500.0,
            "data_source": "synthetic",
        },
        {
            "warehouse_code": "WH-RTM",
            "name": "Europe Rotterdam Hub",
            "city": "Rotterdam",
            "country": "Netherlands",
            "latitude": 51.9244,
            "longitude": 4.4777,
            "storage_capacity_m3": 4800.0,
            "data_source": "synthetic",
        },
        {
            "warehouse_code": "WH-SIN",
            "name": "APAC Singapore Hub",
            "city": "Singapore",
            "country": "Singapore",
            "latitude": 1.3521,
            "longitude": 103.8198,
            "storage_capacity_m3": 4200.0,
            "data_source": "synthetic",
        },
        {
            "warehouse_code": "WH-BOM",
            "name": "South Asia Mumbai Hub",
            "city": "Mumbai",
            "country": "India",
            "latitude": 19.0760,
            "longitude": 72.8777,
            "storage_capacity_m3": 3800.0,
            "data_source": "synthetic",
        },
    ]

    # 3. Twenty synthetic suppliers + historical performance periods
    regions = ["North America", "Western Europe", "Pacific Asia", "South Asia", "LATAM"]
    suppliers = []
    for idx in range(1, 21):
        otd = round(float(np_rng.uniform(0.72, 0.98)), 4)
        defect = round(float(np_rng.uniform(0.005, 0.06)), 4)
        fulfill = round(float(np_rng.uniform(0.84, 0.99)), 4)
        lt_var = round(float(np_rng.uniform(0.3, 3.2)), 3)
        rel_score = round(
            (otd * 100 * 0.35)
            + ((1 - defect) * 100 * 0.25)
            + (max(0.0, 100 - lt_var * 10) * 0.20)
            + (75.0 * 0.10)
            + (fulfill * 100 * 0.10),
            2,
        )
        suppliers.append(
            {
                "supplier_code": f"SUP-{idx:03d}",
                "name": f"Global Partner {idx:02d} Supply Ltd",
                "region": regions[(idx - 1) % len(regions)],
                "expected_lead_time_days": int(np_rng.integers(3, 15)),
                "status": "active",
                "data_source": "synthetic",
                "performance": {
                    "period_start": str(date.today() - timedelta(days=90)),
                    "period_end": str(date.today()),
                    "on_time_delivery_rate": otd,
                    "defect_rate": defect,
                    "fulfillment_rate": fulfill,
                    "lead_time_variance": lt_var,
                    "reliability_score": rel_score,
                    "data_source": "synthetic",
                },
            }
        )

    # 4. Ten synthetic vehicles
    vehicles = [
        {
            "vehicle_code": f"VEH-{idx:03d}",
            "vehicle_type": "Heavy Truck" if idx <= 5 else "Regional Van",
            "capacity_kg": 8000.0 if idx <= 5 else 2500.0,
            "capacity_m3": 42.0 if idx <= 5 else 16.0,
            "fuel_efficiency_km_per_litre": 4.2 if idx <= 5 else 8.5,
            "cost_per_km": 1.65 if idx <= 5 else 0.95,
            "status": "available",
            "data_source": "synthetic",
        }
        for idx in range(1, 11)
    ]

    # 5. Curated subset of DataCo orders (up to max_orders unique orders)
    df_sorted = df.sort_values("order_datetime")
    selected_order_ids = df_sorted["Order Id"].drop_duplicates().tail(max_orders).tolist()
    sub = df_sorted[df_sorted["Order Id"].isin(selected_order_ids)].copy()

    customers_map = {}
    orders_map: dict[int, dict] = {}
    wh_codes = [w["warehouse_code"] for w in warehouses]

    for _, r in sub.iterrows():
        c_code = str(r["customer_code"])
        if c_code not in customers_map:
            customers_map[c_code] = {
                "customer_code": c_code,
                "customer_segment": str(r["Customer Segment"]),
                "city": str(r["Order City"])[:120],
                "region": str(r["Order Region"])[:120],
                "country": str(r["Order Country"])[:120],
                "latitude": float(r["Latitude"]) if pd.notna(r["Latitude"]) else None,
                "longitude": float(r["Longitude"]) if pd.notna(r["Longitude"]) else None,
                "data_source": "historical_public",
            }
        oid = int(r["Order Id"])
        if oid not in orders_map:
            raw_status = str(r["Order Status"])
            mapped_status = (
                "cancelled"
                if raw_status == "CANCELED"
                else "delivered"
                if raw_status in {"COMPLETE", "CLOSED"}
                else "processing"
            )
            sched_days = int(r["Days for shipment (scheduled)"])
            real_days = int(r["Days for shipping (real)"])
            o_dt = pd.to_datetime(r["order_datetime"])
            orders_map[oid] = {
                "order_number": f"ORD-{oid}",
                "customer_code": c_code,
                "warehouse_code": wh_codes[oid % len(wh_codes)],
                "order_date": o_dt.isoformat(),
                "promised_delivery_date": str((o_dt + timedelta(days=sched_days)).date()),
                "status": mapped_status,
                "shipping_mode": str(r["Shipping Mode"]),
                "scheduled_days": sched_days,
                "actual_days": real_days,
                "delivery_status": str(r["Delivery Status"]),
                "late_delivery_risk": int(r["Late_delivery_risk"]),
                "items": [],
            }
        orders_map[oid]["items"].append(
            {
                "sku": f"SKU-{int(r['Product Card Id'])}",
                "quantity": int(r["Order Item Quantity"]),
                "unit_price": round(float(r["Order Item Product Price"]), 2),
                "discount": round(float(r["Order Item Discount"]), 2),
                "line_total": round(float(r["Order Item Total"]), 2),
            }
        )

    # 6. Demand history subset for top 25 SKUs (for forecasting UI & reorder math)
    top_skus = (
        demand_df.groupby("Product Card Id")["observed_quantity"]
        .sum()
        .sort_values(ascending=False)
        .head(25)
        .index.tolist()
    )
    demand_sub = demand_df[demand_df["Product Card Id"].isin(top_skus)].copy()
    demand_records = [
        {
            "sku": f"SKU-{int(r['Product Card Id'])}",
            "demand_date": str(r["order_date"]),
            "observed_quantity": float(r["observed_quantity"]),
            "data_source": "historical_public",
        }
        for _, r in demand_sub.iterrows()
    ]

    # Deterministic inventory stock per warehouse for first 40 products
    inventory_records = []
    for p_idx, prod in enumerate(products[:40]):
        for w_idx, wh in enumerate(warehouses):
            qty = int(np_rng.integers(5, 160))
            if (p_idx + w_idx) % 7 == 0:
                qty = rng.randint(2, max(3, prod["reorder_level"] - 2))
            inventory_records.append(
                {
                    "warehouse_code": wh["warehouse_code"],
                    "sku": prod["sku"],
                    "quantity_on_hand": qty,
                    "quantity_reserved": min(qty, int(np_rng.integers(0, 6))),
                }
            )

    bundle = {
        "seed": SEED,
        "categories": categories,
        "products": products,
        "warehouses": warehouses,
        "suppliers": suppliers,
        "vehicles": vehicles,
        "customers": list(customers_map.values()),
        "orders": list(orders_map.values()),
        "inventory": inventory_records,
        "demand_history": demand_records,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(bundle), encoding="utf-8")
    print(
        f"Generated demo bundle: {len(products)} products, {len(warehouses)} warehouses, "
        f"{len(suppliers)} suppliers, {len(orders_map)} orders, {len(demand_records)} demand rows."
    )
    return bundle


if __name__ == "__main__":
    build_demo_bundle()
