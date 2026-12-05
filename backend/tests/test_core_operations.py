import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.inventory_math import (
    compute_available_stock,
    compute_eoq,
    compute_inventory_position,
    compute_reorder_point,
    compute_safety_stock,
)
from app.utils.csv_utils import sanitize_csv_cell


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def _setup_org_headers(client: TestClient, email: str, slug: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Ops Admin"},
    )
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "Password123!"}
    ).json()
    token = login["access_token"]
    org = client.post(
        "/api/v1/organizations",
        json={"name": f"Org {slug}", "slug": slug},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org["id"]}


def test_inventory_math_and_csv_sanitization() -> None:
    assert compute_available_stock(100, 25) == 75
    assert compute_inventory_position(100, 25, 40) == 115
    ss = compute_safety_stock(daily_demand_std=4.0, lead_time_days=9, z_score=1.65)
    assert ss == 19.8
    rop, ss2 = compute_reorder_point(
        avg_daily_demand=10.0, daily_demand_std=4.0, lead_time_days=9, z_score=1.65
    )
    assert ss2 == 19.8
    assert rop == 109.8
    eoq = compute_eoq(annual_demand=3650.0, ordering_cost=50.0, annual_holding_cost_per_unit=2.0)
    assert eoq == pytest.approx(427.2, rel=1e-2)

    assert sanitize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert sanitize_csv_cell("+cmd|'/C calc'") == "'+cmd|'/C calc'"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM") == "'@SUM"
    assert sanitize_csv_cell("Normal SKU") == "Normal SKU"


def test_end_to_end_core_operations_and_tenant_isolation(client: TestClient) -> None:
    headers_a = _setup_org_headers(client, "admin_a@example.com", "org-alpha")
    headers_b = _setup_org_headers(client, "admin_b@example.com", "org-beta")

    # 1. Products + CSV export formula injection protection
    p_resp = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-100",
            "name": "=DangerousProduct",
            "unit_price": "120.00",
            "unit_cost": "70.00",
            "volume_m3": "0.1000",
            "reorder_level": 15,
        },
        headers=headers_a,
    )
    assert p_resp.status_code == 201
    product_id = p_resp.json()["id"]

    csv_export = client.get("/api/v1/products/export", headers=headers_a)
    assert csv_export.status_code == 200
    assert "'=DangerousProduct" in csv_export.text

    # Cross-org product isolation
    assert client.get(f"/api/v1/products/{product_id}", headers=headers_b).status_code == 404

    # 2. Warehouses + Nearest query
    wh1 = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Mumbai Hub",
            "warehouse_code": "WH-BOM",
            "city": "Mumbai",
            "country": "India",
            "latitude": 19.076,
            "longitude": 72.8777,
            "storage_capacity_m3": "1000.00",
        },
        headers=headers_a,
    ).json()
    wh2 = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Delhi Hub",
            "warehouse_code": "WH-DEL",
            "city": "Delhi",
            "country": "India",
            "latitude": 28.7041,
            "longitude": 77.1025,
            "storage_capacity_m3": "1000.00",
        },
        headers=headers_a,
    ).json()

    nearest = client.get(
        "/api/v1/warehouses/nearest?latitude=18.5204&longitude=73.8567&limit=2",
        headers=headers_a,
    )
    assert nearest.status_code == 200
    assert nearest.json()[0]["warehouse_code"] == "WH-BOM"

    # 3. Inventory Receive + Idempotency + Transfer + Negative Stock Prevention
    rec = client.post(
        "/api/v1/inventory/receive",
        json={
            "warehouse_id": wh1["id"],
            "product_id": product_id,
            "quantity": 50,
            "idempotency_key": "rcpt-001",
        },
        headers=headers_a,
    )
    assert rec.status_code == 200
    # Idempotent replay should NOT double count
    rec_dup = client.post(
        "/api/v1/inventory/receive",
        json={
            "warehouse_id": wh1["id"],
            "product_id": product_id,
            "quantity": 50,
            "idempotency_key": "rcpt-001",
        },
        headers=headers_a,
    )
    assert rec_dup.status_code == 200

    inv_list = client.get("/api/v1/inventory", headers=headers_a).json()
    assert inv_list["items"][0]["quantity_on_hand"] == 50

    # Transfer 10 units from Mumbai to Delhi
    tr = client.post(
        "/api/v1/inventory/transfer",
        json={
            "source_warehouse_id": wh1["id"],
            "destination_warehouse_id": wh2["id"],
            "product_id": product_id,
            "quantity": 10,
        },
        headers=headers_a,
    )
    assert tr.status_code == 200

    # Negative stock adjustment rejected
    neg = client.post(
        "/api/v1/inventory/adjust",
        json={"warehouse_id": wh1["id"], "product_id": product_id, "quantity_delta": -999},
        headers=headers_a,
    )
    assert neg.status_code == 400

    # 4. Orders: Reserve, Prevent Oversell, Cancel Releases Stock, Second Order Ships
    ord1 = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-1001",
            "warehouse_id": wh1["id"],
            "reserve_stock": True,
            "items": [{"product_id": product_id, "quantity": 30}],
        },
        headers=headers_a,
    )
    assert ord1.status_code == 201
    ord1_data = ord1.json()
    assert ord1_data["is_stock_reserved"] is True

    # Attempting to reserve 20 more from WH1 (only 10 available) must fail 409
    ord_oversell = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-OVERSALE",
            "warehouse_id": wh1["id"],
            "reserve_stock": True,
            "items": [{"product_id": product_id, "quantity": 20}],
        },
        headers=headers_a,
    )
    assert ord_oversell.status_code == 409

    # Cancel ORD-1001 releases the 30 units back to available
    cancelled = client.post(f"/api/v1/orders/{ord1_data['id']}/cancel", headers=headers_a)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["is_stock_reserved"] is False

    # Now order 25 units, advance to shipped -> deducts on_hand from 40 to 15
    ord2 = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-1002",
            "warehouse_id": wh1["id"],
            "reserve_stock": True,
            "items": [{"product_id": product_id, "quantity": 25}],
        },
        headers=headers_a,
    ).json()
    for next_status in ("processing", "packed", "shipped"):
        res = client.patch(
            f"/api/v1/orders/{ord2['id']}/status",
            json={"status": next_status},
            headers=headers_a,
        )
        assert res.status_code == 200

    wh1_stock = client.get(f"/api/v1/warehouses/{wh1['id']}/inventory", headers=headers_a).json()
    assert wh1_stock[0]["quantity_on_hand"] == 15
    assert wh1_stock[0]["quantity_reserved"] == 0

    # 5. Supplier & Purchase Order Receive
    sup = client.post(
        "/api/v1/suppliers",
        json={
            "supplier_code": "SUP-01",
            "name": "Apex Components",
            "region": "West",
            "expected_lead_time_days": 5,
        },
        headers=headers_a,
    ).json()
    risk = client.get(f"/api/v1/suppliers/{sup['id']}/risk-score", headers=headers_a).json()
    assert risk["has_sufficient_history"] is False
    assert risk["reliability_score"] is None

    po = client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_id": sup["id"],
            "warehouse_id": wh1["id"],
            "purchase_order_number": "PO-500",
            "items": [{"product_id": product_id, "ordered_quantity": 20, "unit_cost": "70.00"}],
        },
        headers=headers_a,
    ).json()
    po_recv = client.post(
        f"/api/v1/purchase-orders/{po['id']}/receive",
        json={
            "items": [
                {"purchase_order_item_id": po["items"][0]["id"], "received_quantity": 20}
            ]
        },
        headers=headers_a,
    )
    assert po_recv.status_code == 200
    assert po_recv.json()["status"] == "received"

    # 6. Shipment & Simulated Event
    ship = client.post(
        "/api/v1/shipments",
        json={
            "order_id": ord2["id"],
            "warehouse_id": wh1["id"],
            "tracking_number": "TRK-9001",
            "shipping_mode": "First Class",
            "shipping_cost": "45.00",
        },
        headers=headers_a,
    ).json()
    ev = client.post(
        f"/api/v1/shipments/{ship['id']}/events",
        json={"event_type": "departed_hub", "data_source": "simulated", "description": "Sim hop"},
        headers=headers_a,
    )
    assert ev.status_code == 201
    assert ev.json()["data_source"] == "simulated"

    # 7. Dashboard summary reflects real DB totals & null for missing delivery dates
    dash = client.get("/api/v1/dashboard/summary", headers=headers_a)
    assert dash.status_code == 200
    dash_data = dash.json()
    assert dash_data["total_orders"] == 1
    assert dash_data["total_revenue"] == 3000.0
    assert dash_data["gross_profit"] == 1250.0
    assert dash_data["on_time_delivery_rate"] is None
