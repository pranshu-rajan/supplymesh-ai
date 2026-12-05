"""Idempotently seed the isolated Demo Organization and ML ModelVersion records in Neon."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import insert, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.security import generate_opaque_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.auth import (  # noqa: E402
    Organization,
    OrganizationMember,
    Profile,
    User,
)
from app.models.catalog import (  # noqa: E402
    Category,
    Customer,
    Product,
    Supplier,
    SupplierPerformance,
    SupplierProduct,
    Warehouse,
)
from app.models.enums import MembershipStatus, UserRole  # noqa: E402
from app.models.intelligence import DemandHistory, ModelVersion  # noqa: E402
from app.models.operations import (  # noqa: E402
    Inventory,
    Order,
    OrderItem,
    Shipment,
    Vehicle,
)
from app.services.recommendation_service import RecommendationService  # noqa: E402
from app.services.risk_service import RiskCenterService  # noqa: E402

BUNDLE_PATH = ROOT / "data" / "synthetic" / "demo_seed_bundle.json"
ARTIFACT_DIR = ROOT / "backend" / "app" / "ml" / "artifacts"
DEMO_ORG_SLUG = "demo-org"
DEMO_ORG_NAME = "SupplyMesh Demo Enterprise"
DEMO_VIEWER_EMAIL = "demo-viewer@supplymesh.ai"


def _bulk_insert_chunks(db, model, rows: list[dict], chunk_size: int = 1000) -> None:
    for start in range(0, len(rows), chunk_size):
        batch = rows[start : start + chunk_size]
        if batch:
            db.execute(insert(model), batch)


def sync_model_versions(db) -> None:
    for meta_file, model_file in [
        ("demand_forecast_metadata.json", "demand_forecast_model.joblib"),
        ("delay_classifier_metadata.json", "delay_classifier_model.joblib"),
    ]:
        meta_path = ARTIFACT_DIR / meta_file
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        existing = db.execute(
            select(ModelVersion).where(
                ModelVersion.model_name == meta["model_name"],
                ModelVersion.version == meta["version"],
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                ModelVersion(
                    model_name=meta["model_name"],
                    model_type=meta["model_type"],
                    version=meta["version"],
                    dataset_source=meta["dataset_source"],
                    dataset_hash=meta["dataset_hash"],
                    artifact_path=str(ARTIFACT_DIR / model_file),
                    training_date=datetime.fromisoformat(meta["training_date"]),
                    metrics_json={
                        "display_name": meta["display_name"],
                        "validation_metrics": meta["validation_metrics"],
                        "test_metrics": meta["test_metrics"],
                        "model_comparison": meta["model_comparison"],
                        "feature_importance": meta.get("feature_importance", []),
                        "roc_curve": meta.get("roc_curve", []),
                        "pr_curve": meta.get("pr_curve", []),
                        "actual_vs_predicted_sample": meta.get("actual_vs_predicted_sample", []),
                        "limitations": meta.get("limitations", []),
                        "train_samples": meta.get("train_samples"),
                        "validation_samples": meta.get("validation_samples"),
                        "test_samples": meta.get("test_samples"),
                    },
                    feature_schema_json=meta["feature_schema"],
                    is_active=True,
                )
            )
    db.commit()


def seed_demo_organization(max_orders_to_insert: int = 1200) -> None:
    if not BUNDLE_PATH.exists():
        raise FileNotFoundError("Run scripts/generate_demo_data.py first.")
    bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))

    now = datetime.now(UTC)
    db = SessionLocal()
    try:
        sync_model_versions(db)
        print("Synced ModelVersion records.", flush=True)

        demo_org = db.execute(
            select(Organization).where(Organization.slug == DEMO_ORG_SLUG)
        ).scalar_one_or_none()
        if demo_org is None:
            demo_org = Organization(
                name=DEMO_ORG_NAME,
                slug=DEMO_ORG_SLUG,
                base_currency="USD",
                timezone="UTC",
                is_demo=True,
                settings_json={"demo_mode": True},
            )
            db.add(demo_org)
            db.flush()

        demo_user = db.execute(
            select(User).where(User.email == DEMO_VIEWER_EMAIL)
        ).scalar_one_or_none()
        if demo_user is None:
            demo_user = User(
                email=DEMO_VIEWER_EMAIL,
                password_hash=hash_password(generate_opaque_token()),
                is_verified=True,
                is_active=True,
            )
            db.add(demo_user)
            db.flush()
            db.add(Profile(id=demo_user.id, full_name="Demo Viewer (Read-Only)"))
            db.flush()

        membership = db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == demo_org.id,
                OrganizationMember.user_id == demo_user.id,
            )
        ).scalar_one_or_none()
        if membership is None:
            db.add(
                OrganizationMember(
                    organization_id=demo_org.id,
                    user_id=demo_user.id,
                    role=UserRole.DEMO_VIEWER,
                    status=MembershipStatus.ACTIVE,
                )
            )
        db.commit()

        existing_prod = db.execute(
            select(Product.id).where(Product.organization_id == demo_org.id).limit(1)
        ).scalar_one_or_none()
        if existing_prod is not None:
            r_res = RiskCenterService(db).scan_and_generate_alerts(demo_org.id)
            rec_res = RecommendationService(db).generate_recommendations(demo_org.id)
            print(
                f"Demo org already seeded; ModelVersions synced, "
                f"new_alerts={r_res['new_alerts_created']}, new_recs={rec_res['created']}.",
                flush=True,
            )
            return

        # 1. Categories
        cat_rows = []
        cat_ids: dict[str, uuid.UUID] = {}
        for cat_name in bundle["categories"]:
            cid = uuid.uuid4()
            cat_ids[cat_name] = cid
            cat_rows.append({"id": cid, "organization_id": demo_org.id, "name": cat_name})
        _bulk_insert_chunks(db, Category, cat_rows)

        # 2. Products
        prod_rows = []
        prod_meta: dict[str, tuple[uuid.UUID, Decimal]] = {}
        for p in bundle["products"]:
            pid = uuid.uuid4()
            u_cost = Decimal(str(p["unit_cost"]))
            prod_meta[p["sku"]] = (pid, u_cost)
            prod_rows.append(
                {
                    "id": pid,
                    "organization_id": demo_org.id,
                    "category_id": cat_ids.get(p["category"]),
                    "sku": p["sku"],
                    "name": p["name"],
                    "unit_price": Decimal(str(p["unit_price"])),
                    "unit_cost": u_cost,
                    "weight_kg": Decimal(str(p["weight_kg"])),
                    "volume_m3": Decimal(str(p["volume_m3"])),
                    "reorder_level": int(p["reorder_level"]),
                    "is_active": True,
                    "data_source": p["data_source"],
                    "created_at": now,
                    "updated_at": now,
                }
            )
        _bulk_insert_chunks(db, Product, prod_rows)

        # 3. Warehouses
        wh_rows = []
        wh_ids: dict[str, uuid.UUID] = {}
        for w in bundle["warehouses"]:
            wid = uuid.uuid4()
            wh_ids[w["warehouse_code"]] = wid
            wh_rows.append(
                {
                    "id": wid,
                    "organization_id": demo_org.id,
                    "warehouse_code": w["warehouse_code"],
                    "name": w["name"],
                    "city": w["city"],
                    "country": w["country"],
                    "latitude": float(w["latitude"]),
                    "longitude": float(w["longitude"]),
                    "storage_capacity_m3": Decimal(str(w["storage_capacity_m3"])),
                    "operating_status": "active",
                    "data_source": w["data_source"],
                    "created_at": now,
                }
            )
        _bulk_insert_chunks(db, Warehouse, wh_rows)

        # 4. Suppliers, Performance & SupplierProducts
        sup_rows = []
        perf_rows = []
        sp_rows = []
        prod_sku_list = list(prod_meta.items())
        for idx, s in enumerate(bundle["suppliers"]):
            sid = uuid.uuid4()
            sup_rows.append(
                {
                    "id": sid,
                    "organization_id": demo_org.id,
                    "supplier_code": s["supplier_code"],
                    "name": s["name"],
                    "region": s["region"],
                    "expected_lead_time_days": int(s["expected_lead_time_days"]),
                    "status": s["status"],
                    "data_source": s["data_source"],
                    "created_at": now,
                    "updated_at": now,
                }
            )
            perf = s["performance"]
            perf_rows.append(
                {
                    "id": uuid.uuid4(),
                    "organization_id": demo_org.id,
                    "supplier_id": sid,
                    "period_start": date.fromisoformat(perf["period_start"]),
                    "period_end": date.fromisoformat(perf["period_end"]),
                    "on_time_delivery_rate": Decimal(str(perf["on_time_delivery_rate"])),
                    "defect_rate": Decimal(str(perf["defect_rate"])),
                    "fulfillment_rate": Decimal(str(perf["fulfillment_rate"])),
                    "lead_time_variance": Decimal(str(perf["lead_time_variance"])),
                    "reliability_score": Decimal(str(perf["reliability_score"])),
                    "data_source": perf["data_source"],
                }
            )
            for offset in range(8):
                _, (pid, u_cost) = prod_sku_list[(idx * 5 + offset) % len(prod_sku_list)]
                sp_rows.append(
                    {
                        "id": uuid.uuid4(),
                        "organization_id": demo_org.id,
                        "supplier_id": sid,
                        "product_id": pid,
                        "procurement_price": u_cost,
                        "minimum_order_quantity": 10,
                        "lead_time_days": int(s["expected_lead_time_days"]),
                    }
                )
        _bulk_insert_chunks(db, Supplier, sup_rows)
        _bulk_insert_chunks(db, SupplierPerformance, perf_rows)
        _bulk_insert_chunks(db, SupplierProduct, sp_rows)

        # 5. Vehicles & Inventory
        veh_rows = [
            {
                "id": uuid.uuid4(),
                "organization_id": demo_org.id,
                "vehicle_code": v["vehicle_code"],
                "vehicle_type": v["vehicle_type"],
                "capacity_kg": Decimal(str(v["capacity_kg"])),
                "capacity_m3": Decimal(str(v["capacity_m3"])),
                "fuel_efficiency_km_per_litre": Decimal(str(v["fuel_efficiency_km_per_litre"])),
                "cost_per_km": Decimal(str(v["cost_per_km"])),
                "status": v["status"],
                "data_source": v["data_source"],
            }
            for v in bundle["vehicles"]
        ]
        _bulk_insert_chunks(db, Vehicle, veh_rows)

        inv_rows = [
            {
                "id": uuid.uuid4(),
                "organization_id": demo_org.id,
                "warehouse_id": wh_ids[inv["warehouse_code"]],
                "product_id": prod_meta[inv["sku"]][0],
                "quantity_on_hand": int(inv["quantity_on_hand"]),
                "quantity_reserved": int(inv["quantity_reserved"]),
                "updated_at": now,
            }
            for inv in bundle["inventory"]
        ]
        _bulk_insert_chunks(db, Inventory, inv_rows)

        # 6. Customers
        orders_subset = bundle["orders"][-max_orders_to_insert:]
        needed_cust_codes = {o["customer_code"] for o in orders_subset}
        cust_rows = []
        cust_ids: dict[str, uuid.UUID] = {}
        for c in bundle["customers"]:
            if c["customer_code"] not in needed_cust_codes:
                continue
            cid = uuid.uuid4()
            cust_ids[c["customer_code"]] = cid
            cust_rows.append(
                {
                    "id": cid,
                    "organization_id": demo_org.id,
                    "customer_code": c["customer_code"],
                    "customer_segment": c["customer_segment"],
                    "city": c["city"],
                    "region": c["region"],
                    "country": c["country"],
                    "latitude": c["latitude"],
                    "longitude": c["longitude"],
                    "data_source": c["data_source"],
                }
            )
        _bulk_insert_chunks(db, Customer, cust_rows)
        print(f"Inserted catalog & {len(cust_rows)} customers.", flush=True)

        # 7. Orders, OrderItems & Shipments
        order_rows = []
        item_rows = []
        ship_rows = []
        for o in orders_subset:
            wid = wh_ids[o["warehouse_code"]]
            order_dt = datetime.fromisoformat(o["order_date"])
            if order_dt.tzinfo is None:
                order_dt = order_dt.replace(tzinfo=UTC)
            total_amt = sum(Decimal(str(it["line_total"])) for it in o["items"])
            oid = uuid.uuid4()
            order_rows.append(
                {
                    "id": oid,
                    "organization_id": demo_org.id,
                    "customer_id": cust_ids[o["customer_code"]],
                    "warehouse_id": wid,
                    "order_number": o["order_number"],
                    "order_date": order_dt,
                    "promised_delivery_date": date.fromisoformat(o["promised_delivery_date"]),
                    "status": o["status"],
                    "total_amount": total_amt,
                    "currency": "USD",
                    "data_source": "historical_public",
                    "created_at": now,
                    "updated_at": now,
                }
            )
            for it in o["items"]:
                item_rows.append(
                    {
                        "id": uuid.uuid4(),
                        "organization_id": demo_org.id,
                        "order_id": oid,
                        "product_id": prod_meta[it["sku"]][0],
                        "quantity": int(it["quantity"]),
                        "unit_price": Decimal(str(it["unit_price"])),
                        "discount": Decimal(str(it["discount"])),
                        "line_total": Decimal(str(it["line_total"])),
                    }
                )

            est_date = date.fromisoformat(o["promised_delivery_date"])
            act_date = (
                (order_dt + timedelta(days=int(o["actual_days"]))).date()
                if o["status"] == "delivered"
                else None
            )
            ship_status = (
                "cancelled"
                if o["status"] == "cancelled"
                else "delayed"
                if o["status"] == "delivered" and o["late_delivery_risk"] == 1
                else "delivered"
                if o["status"] == "delivered"
                else "in_transit"
            )
            ship_rows.append(
                {
                    "id": uuid.uuid4(),
                    "organization_id": demo_org.id,
                    "order_id": oid,
                    "warehouse_id": wid,
                    "tracking_number": f"TRK-{o['order_number']}",
                    "shipping_mode": o["shipping_mode"],
                    "scheduled_dispatch_date": order_dt,
                    "actual_dispatch_date": order_dt,
                    "estimated_delivery_date": est_date,
                    "actual_delivery_date": act_date,
                    "shipping_cost": Decimal("18.50"),
                    "distance_km": None,
                    "status": ship_status,
                    "data_source": "historical_public",
                }
            )

        _bulk_insert_chunks(db, Order, order_rows)
        _bulk_insert_chunks(db, OrderItem, item_rows)
        _bulk_insert_chunks(db, Shipment, ship_rows)
        print(f"Inserted {len(order_rows)} orders & shipments.", flush=True)

        # 8. Demand History
        demand_rows = [
            {
                "id": uuid.uuid4(),
                "organization_id": demo_org.id,
                "product_id": prod_meta[d["sku"]][0],
                "warehouse_id": None,
                "demand_date": date.fromisoformat(d["demand_date"]),
                "observed_quantity": Decimal(str(d["observed_quantity"])),
                "data_source": "historical_public",
            }
            for d in bundle["demand_history"]
            if d["sku"] in prod_meta
        ]
        _bulk_insert_chunks(db, DemandHistory, demand_rows)
        db.commit()
        RiskCenterService(db).scan_and_generate_alerts(demo_org.id)
        RecommendationService(db).generate_recommendations(demo_org.id)
        print(
            f"Seeded {DEMO_ORG_SLUG}: {len(prod_rows)} products, {len(wh_rows)} warehouses, "
            f"{len(order_rows)} orders, {len(demand_rows)} demand_history rows.",
            flush=True,
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_organization()
