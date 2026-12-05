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
from app.ml.inference.delay_predictor import classify_risk_level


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


def _auth_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": "ml_analyst@example.com", "password": "Password123!", "full_name": "ML"},
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": "ml_analyst@example.com", "password": "Password123!"}
    ).json()["access_token"]
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": "ML Org", "slug": "ml-org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_risk_level_thresholds() -> None:
    assert classify_risk_level(0.15) == "low"
    assert classify_risk_level(0.30) == "medium"
    assert classify_risk_level(0.59) == "medium"
    assert classify_risk_level(0.60) == "high"
    assert classify_risk_level(0.80) == "critical"


def test_demand_forecast_and_delay_prediction_endpoints(client: TestClient) -> None:
    headers = _auth_headers(client)

    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-365",
            "name": "Perfect Fitness Rip Deck",
            "unit_price": "59.99",
            "unit_cost": "35.00",
        },
        headers=headers,
    ).json()

    # 7-day forecast prediction & persistence
    fc = client.post(
        "/api/v1/forecasting/predict",
        json={"product_id": prod["id"], "horizon_days": 7},
        headers=headers,
    )
    assert fc.status_code == 200
    fc_data = fc.json()
    assert len(fc_data["forecasts"]) == 7
    assert all(p["predicted_quantity"] >= 0 for p in fc_data["forecasts"])

    hist = client.get("/api/v1/forecasting/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 7

    # Ad-hoc pre-dispatch delay prediction
    delay = client.post(
        "/api/v1/predictions/delay",
        json={
            "shipping_mode": "Second Class",
            "scheduled_shipping_days": 2,
            "category_name": "Cleats",
            "customer_segment": "Consumer",
            "order_region": "Western Europe",
            "market": "Europe",
            "order_quantity": 3,
            "order_value": 179.97,
        },
        headers=headers,
    )
    assert delay.status_code == 200
    d_data = delay.json()
    assert 0.0 <= d_data["delay_probability"] <= 1.0
    assert d_data["risk_level"] in {"low", "medium", "high", "critical"}
    assert len(d_data["recommended_mitigations"]) >= 1

    # Shipment-linked prediction persistence
    wh = client.post(
        "/api/v1/warehouses",
        json={
            "name": "WH1",
            "warehouse_code": "WH-1",
            "city": "NY",
            "country": "US",
            "latitude": 40.7,
            "longitude": -74.0,
            "storage_capacity_m3": "1000",
        },
        headers=headers,
    ).json()
    order = client.post(
        "/api/v1/orders",
        json={"order_number": "ORD-ML-1", "items": [{"product_id": prod["id"], "quantity": 2}]},
        headers=headers,
    ).json()
    ship = client.post(
        "/api/v1/shipments",
        json={
            "order_id": order["id"],
            "warehouse_id": wh["id"],
            "tracking_number": "TRK-ML-1",
            "shipping_mode": "First Class",
            "shipping_cost": "19.00",
        },
        headers=headers,
    ).json()
    ship_pred = client.post(
        "/api/v1/predictions/delay",
        json={"shipment_id": ship["id"]},
        headers=headers,
    )
    assert ship_pred.status_code == 200
    assert ship_pred.json()["shipment_id"] == ship["id"]

    # Model metadata & metrics endpoints
    models = client.get("/api/v1/models", headers=headers)
    assert models.status_code == 200
    assert len(models.json()) == 2
    assert client.get("/api/v1/forecasting/model-metrics", headers=headers).status_code == 200
    assert client.get("/api/v1/predictions/model-metrics", headers=headers).status_code == 200
