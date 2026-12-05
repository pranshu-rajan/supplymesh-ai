import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.external_intel_service import (
    _classify_weather_severity,
    clear_external_intel_cache,
)


@pytest.fixture()
def intel_client() -> Generator[TestClient, None, None]:
    clear_external_intel_cache()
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
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def _setup_org(client: TestClient, email: str, slug: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": slug},
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
    ).json()["access_token"]
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": f"Org {slug}", "slug": slug, "base_currency": "USD"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["id"]
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_weather_severity_classification() -> None:
    sev_ok, _ = _classify_weather_severity(0, 12.0, 10.0, 0.0)
    assert sev_ok == "normal"
    sev_adv, _ = _classify_weather_severity(63, 42.0, 75.0, 6.0)
    assert sev_adv == "advisory"
    sev_bad, _ = _classify_weather_severity(95, 70.0, 90.0, 22.0)
    assert sev_bad == "severe"


def test_external_intel_endpoints_mocked_and_cached(
    intel_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _setup_org(intel_client, "intel_user@example.com", "intel-hub")
    call_counter = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

        def json(self) -> dict:
            return self._payload

    class FakeHttpClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, params=None, headers=None):
            call_counter["count"] += 1
            if "open-meteo" in url:
                return FakeResp(
                    200,
                    {
                        "current": {
                            "temperature_2m": 24.5,
                            "precipitation": 16.0,
                            "wind_speed_10m": 32.0,
                            "wind_gusts_10m": 64.0,
                            "weather_code": 95,
                        },
                        "daily": {"precipitation_probability_max": [85, 60, 20]},
                    },
                )
            if "frankfurter" in url:
                return FakeResp(
                    200,
                    {"base": "USD", "date": "2026-12-04", "rates": {"EUR": 0.92, "INR": 84.5}},
                )
            if "gdeltproject" in url:
                if params and params.get("mode") == "ArtList":
                    return FakeResp(
                        200,
                        {
                            "articles": [
                                {
                                    "title": "Rotterdam Port Delays Surge",
                                    "url": "https://example.com/rotterdam",
                                    "domain": "reuters.com",
                                    "seendate": "20261205T100000Z",
                                    "sourcecountry": "Netherlands",
                                }
                            ]
                        },
                    )
                return FakeResp(
                    200, {"timeline": [{"data": [{"date": "20261205", "value": 1.25}]}]}
                )
            if "photon" in url:
                return FakeResp(
                    200,
                    {
                        "features": [
                            {
                                "geometry": {"coordinates": [72.8777, 19.076]},
                                "properties": {
                                    "name": "Mumbai",
                                    "city": "Mumbai",
                                    "countrycode": "IN",
                                },
                            }
                        ]
                    },
                )
            return FakeResp(404, {})

    monkeypatch.setattr("app.services.external_intel_service.httpx.Client", FakeHttpClient)

    caps = intel_client.get("/api/v1/intel/capabilities", headers=headers)
    assert caps.status_code == 200
    assert "open-meteo" in caps.json()["zero_key_apis"]

    wx1 = intel_client.get(
        "/api/v1/intel/weather?latitude=19.076&longitude=72.8777", headers=headers
    )
    assert wx1.status_code == 200
    assert wx1.json()["severity"] == "severe"
    assert wx1.json()["condition"] == "Thunderstorm"

    # Second call served from TTL cache without incrementing call_counter
    before = call_counter["count"]
    wx2 = intel_client.get(
        "/api/v1/intel/weather?latitude=19.076&longitude=72.8777", headers=headers
    )
    assert wx2.status_code == 200
    assert call_counter["count"] == before

    fx = intel_client.get("/api/v1/intel/fx?base_currency=USD", headers=headers)
    assert fx.status_code == 200
    assert fx.json()["rates"]["INR"] == 84.5

    dis = intel_client.get("/api/v1/intel/disruptions?query=port", headers=headers)
    assert dis.status_code == 200
    assert dis.json()["provider"] == "gdelt_doc_2.0"
    assert dis.json()["articles"][0]["title"] == "Rotterdam Port Delays Surge"

    geo = intel_client.get("/api/v1/intel/geocode?q=Mumbai", headers=headers)
    assert geo.status_code == 200
    assert geo.json()["results"][0]["latitude"] == pytest.approx(19.076, rel=1e-3)


def test_rag_copilot_tenant_isolation_fallback_and_groq(
    intel_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers_a = _setup_org(intel_client, "rag_a@example.com", "rag-alpha")
    headers_b = _setup_org(intel_client, "rag_b@example.com", "rag-beta")

    # Seed Org A only with secret low-stock SKU & warehouse
    prod_a = intel_client.post(
        "/api/v1/products",
        json={
            "sku": "ALPHA-SECRET-99",
            "name": "Alpha Cryo Valve",
            "unit_price": "250.00",
            "unit_cost": "140.00",
            "reorder_level": 40,
        },
        headers=headers_a,
    ).json()
    wh_a = intel_client.post(
        "/api/v1/warehouses",
        json={
            "name": "Alpha Vault",
            "warehouse_code": "WH-ALPH",
            "city": "Boston",
            "country": "US",
            "latitude": 42.3601,
            "longitude": -71.0589,
            "storage_capacity_m3": "1000",
        },
        headers=headers_a,
    ).json()
    intel_client.post(
        "/api/v1/inventory/receive",
        json={"warehouse_id": wh_a["id"], "product_id": prod_a["id"], "quantity": 5},
        headers=headers_a,
    )

    # 1. Deterministic fallback when GROQ_API_KEY is unset
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    try:
        res_a = intel_client.post(
            "/api/v1/copilot/ask",
            json={"question": "Which products are low on stock and how does EOQ work?"},
            headers=headers_a,
        )
        assert res_a.status_code == 200
        body_a = res_a.json()
        assert body_a["provider"] == "local_grounded_fallback"
        assert "ALPHA-SECRET-99" in body_a["answer"]
        assert "docs_tfidf" in body_a["grounded_sources"]

        # Tenant B must NEVER see Tenant A's SKU or warehouse
        res_b = intel_client.post(
            "/api/v1/copilot/ask",
            json={"question": "Which products are low on stock?"},
            headers=headers_b,
        )
        assert res_b.status_code == 200
        assert "ALPHA-SECRET-99" not in res_b.json()["answer"]

        # 2. Live Groq synthesis (mocked httpx POST)
        monkeypatch.setenv("GROQ_API_KEY", "gsk_test_mock_key")
        get_settings.cache_clear()

        class FakeGroqResp:
            status_code = 200

            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "Low-stock alert for `ALPHA-SECRET-99` at `WH-ALPH` "
                                    "(5 avail <= ROP 40)."
                                )
                            }
                        }
                    ]
                }

        class FakeGroqClient:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args) -> None:
                return None

            def post(self, url: str, headers=None, json=None):
                assert "groq.com" in url
                assert "ALPHA-SECRET-99" in str(json["messages"])
                return FakeGroqResp()

        monkeypatch.setattr("app.services.rag_service.httpx.Client", FakeGroqClient)
        groq_res = intel_client.post(
            "/api/v1/copilot/ask",
            json={"question": "Summarize my urgent stock risks."},
            headers=headers_a,
        )
        assert groq_res.status_code == 200
        assert groq_res.json()["provider"] == "groq"
        assert "ALPHA-SECRET-99" in groq_res.json()["answer"]
    finally:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        get_settings.cache_clear()
