from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint_returns_ok_for_get_and_head() -> None:
    get_resp = client.get("/")
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "ok"
    assert get_resp.json()["health"] == "/health"

    head_resp = client.head("/")
    assert head_resp.status_code == 200


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "SupplyMesh AI"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_ready_endpoint_handles_unreachable_db_gracefully(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.endpoints.health.check_database_connectivity",
        lambda: (False, "unreachable: OperationalError"),
    )
    response = client.get("/ready")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert "unreachable" in data["database"]


def test_ready_endpoint_reports_ready_when_db_ok(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.endpoints.health.check_database_connectivity",
        lambda: (True, "connected"),
    )
    response = client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"
