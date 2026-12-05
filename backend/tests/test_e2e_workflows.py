import os
import tempfile
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.operations import Vehicle


@pytest.fixture()
def e2e_env() -> Generator[tuple[TestClient, sessionmaker], None, None]:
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
        yield test_client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def _register_org(
    client: TestClient, email: str, org_name: str, slug: str
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": org_name},
    )
    assert reg.status_code == 201
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
    ).json()["access_token"]
    org = client.post(
        "/api/v1/organizations",
        json={"name": org_name, "slug": slug, "base_currency": "USD"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org["id"]}, org["id"]


def test_full_supply_chain_e2e_lifecycle(e2e_env: tuple[TestClient, sessionmaker]) -> None:
    client, SessionMaker = e2e_env
    headers, org_id = _register_org(client, "e2e_owner@example.com", "E2E Logistics", "e2e-org")

    # 1. Category & Product
    cat = client.post(
        "/api/v1/categories",
        json={"name": "Electronics", "description": "Sensors and controllers"},
        headers=headers,
    )
    assert cat.status_code == 201
    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "E2E-SEN-01",
            "name": "Telemetry Gateway",
            "category_id": cat.json()["id"],
            "unit_price": "150.00",
            "unit_cost": "85.00",
            "weight_kg": "2.5",
            "volume_m3": "0.04",
            "reorder_level": 20,
        },
        headers=headers,
    ).json()

    # 2. Warehouses + Nearest spatial query
    wh_west = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Newark Hub",
            "warehouse_code": "WH-EWR",
            "city": "Newark",
            "country": "US",
            "latitude": 40.7357,
            "longitude": -74.1724,
            "storage_capacity_m3": "5000",
        },
        headers=headers,
    ).json()
    wh_mid = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Chicago Hub",
            "warehouse_code": "WH-ORD",
            "city": "Chicago",
            "country": "US",
            "latitude": 41.8781,
            "longitude": -87.6298,
            "storage_capacity_m3": "4000",
        },
        headers=headers,
    ).json()
    nearest = client.get(
        f"/api/v1/warehouses/nearest?latitude=40.7128&longitude=-74.0060&product_id={prod['id']}",
        headers=headers,
    )
    assert nearest.status_code == 200
    assert nearest.json()[0]["warehouse_code"] == "WH-EWR"

    # 3. Inventory receive & supplier link
    rec = client.post(
        "/api/v1/inventory/receive",
        json={"warehouse_id": wh_west["id"], "product_id": prod["id"], "quantity": 18},
        headers=headers,
    )
    assert rec.status_code == 200
    sup = client.post(
        "/api/v1/suppliers",
        json={
            "supplier_code": "SUP-E2E",
            "name": "Reliable Hardware Ltd",
            "region": "North America",
            "expected_lead_time_days": 5,
        },
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/suppliers/{sup['id']}/products",
        json={
            "product_id": prod["id"],
            "procurement_price": "85.00",
            "minimum_order_quantity": 25,
            "lead_time_days": 5,
        },
        headers=headers,
    )

    # 4. Order reservation -> processing -> packed -> shipped + Shipment & ML delay prediction
    order = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-E2E-1",
            "warehouse_id": wh_west["id"],
            "reserve_stock": True,
            "items": [{"product_id": prod["id"], "quantity": 10}],
        },
        headers=headers,
    ).json()
    for next_st in ("processing", "packed", "shipped"):
        assert (
            client.patch(
                f"/api/v1/orders/{order['id']}/status",
                json={"status": next_st},
                headers=headers,
            ).status_code
            == 200
        )

    ship = client.post(
        "/api/v1/shipments",
        json={
            "order_id": order["id"],
            "warehouse_id": wh_west["id"],
            "tracking_number": "TRK-E2E-1",
            "shipping_mode": "Second Class",
            "shipping_cost": "32.50",
        },
        headers=headers,
    ).json()
    delay_pred = client.post(
        f"/api/v1/predictions/delay?shipment_id={ship['id']}",
        json={
            "shipping_mode": "Second Class",
            "scheduled_shipping_days": 3,
            "category_name": "Electronics",
            "customer_segment": "Corporate",
            "order_region": "US East",
            "market": "USCA",
            "order_quantity": 10,
            "order_value": 1500.0,
        },
        headers=headers,
    )
    assert delay_pred.status_code == 200
    assert 0.0 <= delay_pred.json()["delay_probability"] <= 1.0

    # 5. Demand forecast + Optimization (Allocation + VRP)
    fc = client.post(
        "/api/v1/forecasting/predict",
        json={"product_id": prod["id"], "horizon_days": 7},
        headers=headers,
    )
    assert fc.status_code == 200
    assert len(fc.json()["forecasts"]) == 7

    alloc = client.post(
        "/api/v1/optimization/warehouse-allocation",
        json={
            "product_id": prod["id"],
            "requested_quantity": 5,
            "dest_latitude": 40.7128,
            "dest_longitude": -74.006,
            "allow_splitting": False,
        },
        headers=headers,
    )
    assert alloc.status_code == 200
    assert alloc.json()["optimized_milp"]["allocated_quantity"] == 5

    with SessionMaker() as db:
        db.add(
            Vehicle(
                organization_id=uuid.UUID(org_id),
                vehicle_code="VEH-E2E-01",
                vehicle_type="Box Truck",
                capacity_kg=2500,
                capacity_m3=30,
                fuel_efficiency_km_per_litre=7.5,
                cost_per_km=1.4,
                status="available",
                data_source="synthetic",
            )
        )
        db.commit()

    vrp = client.post(
        "/api/v1/optimization/routes",
        json={
            "warehouse_id": wh_west["id"],
            "stops": [
                {
                    "stop_id": "DROP-1",
                    "label": "Manhattan",
                    "latitude": 40.758,
                    "longitude": -73.9855,
                    "demand_kg": 120,
                }
            ],
        },
        headers=headers,
    )
    assert vrp.status_code == 200
    assert vrp.json()["route_plan_id"] is not None

    # 6. Risk scan -> Recommendation -> Manager approval -> Draft PO -> What-If -> Reports & Audit
    # Inventory is now 8 units (18 received - 10 shipped), below reorder_level 20
    scan = client.post("/api/v1/risks/scan", headers=headers)
    assert scan.status_code == 200
    assert scan.json()["new_alerts_created"] >= 1

    gen = client.post("/api/v1/recommendations/generate", headers=headers)
    assert gen.status_code == 200
    assert gen.json()["created"] >= 1
    rec_id = client.get("/api/v1/recommendations", headers=headers).json()["items"][0]["id"]
    approved = client.post(f"/api/v1/recommendations/{rec_id}/approve", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["draft_purchase_order"] is not None

    sim = client.post(
        "/api/v1/simulations",
        json={
            "scenario_name": "E2E Fuel Shock",
            "scenario_type": "fuel_price_increase",
            "parameters": {"percentage": 25},
        },
        headers=headers,
    )
    assert sim.status_code == 200
    assert sim.json()["results"]["data_nature"] == "simulated"

    csv_export = client.get("/api/v1/reports/sales?format=csv", headers=headers)
    assert csv_export.status_code == 200
    assert "ORD-E2E-1" in csv_export.text

    audits = client.get("/api/v1/audit-logs", headers=headers)
    assert audits.status_code == 200
    assert audits.json()["total"] >= 5

    # Ensure wh_mid still exists in tenant isolation check context
    assert wh_mid["warehouse_code"] == "WH-ORD"


def test_negative_cross_tenant_and_role_boundaries(
    e2e_env: tuple[TestClient, sessionmaker],
) -> None:
    client, _ = e2e_env
    headers_a, org_a_id = _register_org(client, "tenant_a@example.com", "Tenant A", "tenant-a")
    headers_b, _ = _register_org(client, "tenant_b@example.com", "Tenant B", "tenant-b")

    # Tenant A creates product, warehouse, inventory, order, and low-stock recommendation
    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "ISO-01",
            "name": "Isolated Product",
            "unit_price": "99",
            "unit_cost": "45",
            "reorder_level": 50,
        },
        headers=headers_a,
    ).json()
    wh = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Tenant A Hub",
            "warehouse_code": "WH-TA",
            "city": "Austin",
            "country": "US",
            "latitude": 30.2672,
            "longitude": -97.7431,
            "storage_capacity_m3": "1000",
        },
        headers=headers_a,
    ).json()
    client.post(
        "/api/v1/inventory/receive",
        json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 10},
        headers=headers_a,
    )
    ord_a = client.post(
        "/api/v1/orders",
        json={"order_number": "ORD-ISO-1", "items": [{"product_id": prod["id"], "quantity": 2}]},
        headers=headers_a,
    ).json()
    client.post("/api/v1/recommendations/generate", headers=headers_a)
    rec_a_id = client.get("/api/v1/recommendations", headers=headers_a).json()["items"][0]["id"]

    # Negative cross-tenant attempts by Tenant B (using Tenant B's own org header -> 404/400)
    assert client.get(f"/api/v1/products/{prod['id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/orders/{ord_a['id']}", headers=headers_b).status_code == 404
    assert (
        client.post(f"/api/v1/orders/{ord_a['id']}/cancel", headers=headers_b).status_code == 404
    )
    assert (
        client.post(f"/api/v1/recommendations/{rec_a_id}/approve", headers=headers_b).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/inventory/receive",
            json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 5},
            headers=headers_b,
        ).status_code
        == 404
    )

    # Tenant B trying to impersonate Tenant A header directly -> 403
    forged_headers = {"Authorization": headers_b["Authorization"], "X-Organization-Id": org_a_id}
    assert client.get("/api/v1/products", headers=forged_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=forged_headers).status_code == 403

    # Add a data_analyst to Tenant A and check RBAC boundaries
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "analyst_a@example.com",
            "password": "StrongPassword123!",
            "full_name": "Ana",
        },
    )
    analyst_token = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst_a@example.com", "password": "StrongPassword123!"},
    ).json()["access_token"]
    client.post(
        "/api/v1/members",
        json={"email": "analyst_a@example.com", "role": "data_analyst"},
        headers=headers_a,
    )
    analyst_headers = {"Authorization": f"Bearer {analyst_token}", "X-Organization-Id": org_a_id}

    # Analyst CAN forecast & simulate, CANNOT mutate inventory, approve POs, or view audit logs
    assert (
        client.post(
            "/api/v1/forecasting/predict",
            json={"product_id": prod["id"], "horizon_days": 7},
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/simulations",
            json={
                "scenario_name": "Analyst Read Sim",
                "scenario_type": "demand_increase",
                "parameters": {"percentage": 15},
            },
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/inventory/receive",
            json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 1},
            headers=analyst_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/recommendations/{rec_a_id}/approve", headers=analyst_headers
        ).status_code
        == 403
    )
    assert client.get("/api/v1/audit-logs", headers=analyst_headers).status_code == 403

    # Demo viewer cannot run mutations even against its own demo organization
    demo_token = client.post("/api/v1/auth/demo").json()["access_token"]
    demo_headers = {"Authorization": f"Bearer {demo_token}"}
    assert (
        client.post(
            "/api/v1/products",
            json={"sku": "DEMO-X", "name": "Blocked", "unit_price": "10", "unit_cost": "5"},
            headers=demo_headers,
        ).status_code
        == 403
    )
    assert client.post("/api/v1/risks/scan", headers=demo_headers).status_code == 403
