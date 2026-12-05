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


def _setup_admin_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": "intel_admin@example.com", "password": "Password123!", "full_name": "Admin"},
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": "intel_admin@example.com", "password": "Password123!"}
    ).json()["access_token"]
    org = client.post(
        "/api/v1/organizations",
        json={"name": "Intel Org", "slug": "intel-org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org["id"]}


def test_supplier_weights_risk_center_recommendations_simulator_reports_and_audit(
    client: TestClient,
) -> None:
    headers = _setup_admin_headers(client)

    # 1. Configurable Supplier Weights validation (must sum to 100)
    bad_w = client.put(
        "/api/v1/suppliers/weights",
        json={
            "on_time_delivery": 50,
            "product_quality": 25,
            "lead_time_consistency": 20,
            "cost_competitiveness": 10,
            "fulfillment": 10,
        },
        headers=headers,
    )
    assert bad_w.status_code == 400

    good_w = client.put(
        "/api/v1/suppliers/weights",
        json={
            "on_time_delivery": 40,
            "product_quality": 25,
            "lead_time_consistency": 15,
            "cost_competitiveness": 10,
            "fulfillment": 10,
        },
        headers=headers,
    )
    assert good_w.status_code == 200
    assert good_w.json()["on_time_delivery"] == 40

    # Create product, warehouse, low stock, supplier -> link
    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-RISK",
            "name": "Critical Sensor",
            "unit_price": "100",
            "unit_cost": "60",
            "reorder_level": 25,
        },
        headers=headers,
    ).json()
    wh = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Risk Hub",
            "warehouse_code": "WH-RSK",
            "city": "Chicago",
            "country": "US",
            "latitude": 41.8781,
            "longitude": -87.6298,
            "storage_capacity_m3": "1000",
        },
        headers=headers,
    ).json()
    client.post(
        "/api/v1/inventory/receive",
        json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 5},
        headers=headers,
    )
    sup = client.post(
        "/api/v1/suppliers",
        json={
            "supplier_code": "SUP-RSK",
            "name": "Backup Vendor",
            "region": "Midwest",
            "expected_lead_time_days": 5,
        },
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/suppliers/{sup['id']}/products",
        json={
            "product_id": prod["id"],
            "procurement_price": "60.00",
            "minimum_order_quantity": 10,
            "lead_time_days": 5,
        },
        headers=headers,
    )

    # 2. Idempotent Risk Scan
    scan1 = client.post("/api/v1/risks/scan", headers=headers)
    assert scan1.status_code == 200
    assert scan1.json()["new_alerts_created"] >= 1

    scan2 = client.post("/api/v1/risks/scan", headers=headers)
    assert scan2.status_code == 200
    assert scan2.json()["new_alerts_created"] == 0

    alerts = client.get("/api/v1/risks", headers=headers).json()["items"]
    assert len(alerts) >= 1
    alert_id = alerts[0]["id"]
    assert (
        client.patch(
            f"/api/v1/risks/{alert_id}/status",
            json={"status": "acknowledged"},
            headers=headers,
        ).status_code
        == 200
    )

    # 3. Recommendation Generation + Manager Approval creating Draft PO
    gen = client.post("/api/v1/recommendations/generate", headers=headers)
    assert gen.status_code == 200
    assert gen.json()["created"] >= 1

    recs = client.get("/api/v1/recommendations", headers=headers).json()["items"]
    rec_id = recs[0]["id"]
    approved = client.post(f"/api/v1/recommendations/{rec_id}/approve", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["draft_purchase_order"] is not None

    # 4. What-If Simulator (verify operational inventory untouched)
    sim = client.post(
        "/api/v1/simulations",
        json={
            "scenario_name": "Peak Demand +30%",
            "scenario_type": "demand_increase",
            "parameters": {"percentage": 30},
        },
        headers=headers,
    )
    assert sim.status_code == 200
    sim_id = sim.json()["id"]
    assert sim.json()["results"]["data_nature"] == "simulated"
    assert (
        client.get(f"/api/v1/simulations/{sim_id}/comparison", headers=headers).status_code == 200
    )

    # Inventory remains untouched at 5 units
    inv = client.get("/api/v1/inventory", headers=headers).json()["items"]
    assert inv[0]["quantity_on_hand"] == 5

    # 5. Reports (JSON + CSV) & Audit Logs
    rep_json = client.get("/api/v1/reports/inventory", headers=headers)
    assert rep_json.status_code == 200
    assert rep_json.json()["row_count"] == 1

    rep_csv = client.get("/api/v1/reports/scenario_comparison?format=csv", headers=headers)
    assert rep_csv.status_code == 200
    assert "Peak Demand +30%" in rep_csv.text

    audits = client.get("/api/v1/audit-logs", headers=headers)
    assert audits.status_code == 200
    assert audits.json()["total"] >= 4
