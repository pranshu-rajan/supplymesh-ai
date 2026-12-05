"""Lightweight reproducible API latency & throughput benchmark for SupplyMesh AI.

By default runs in-process via FastAPI TestClient over an isolated temporary
SQLite test database seeded with sample operational rows so Neon production
databases are never mutated. Optionally pass --base-url to benchmark a live
local Uvicorn server directly over HTTP.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
os.environ.setdefault("MODEL_ARTIFACT_DIR", str(BACKEND_DIR / "app" / "ml" / "artifacts"))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.operations import Vehicle  # noqa: E402


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, max(0, int(round((pct / 100.0) * (len(sorted_values) - 1)))))
    return round(sorted_values[idx], 2)


def run_inprocess_benchmark(iterations: int, concurrency: int) -> list[dict[str, object]]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db() -> Session:
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    results: list[dict[str, object]] = []
    try:
        with TestClient(app) as client:
            client.post(
                "/api/v1/auth/register",
                json={
                    "email": "bench@supplymesh.ai",
                    "password": "BenchPassword123!",
                    "full_name": "Benchmark Runner",
                },
            )
            token = client.post(
                "/api/v1/auth/login",
                json={"email": "bench@supplymesh.ai", "password": "BenchPassword123!"},
            ).json()["access_token"]
            org_id = client.post(
                "/api/v1/organizations",
                json={"name": "Bench Org", "slug": "bench-org"},
                headers={"Authorization": f"Bearer {token}"},
            ).json()["id"]
            headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

            prod = client.post(
                "/api/v1/products",
                json={
                    "sku": "BENCH-SKU-1",
                    "name": "Benchmark Sensor",
                    "unit_price": "120.00",
                    "unit_cost": "70.00",
                    "reorder_level": 20,
                },
                headers=headers,
            ).json()
            wh = client.post(
                "/api/v1/warehouses",
                json={
                    "name": "Bench Hub",
                    "warehouse_code": "WH-BNCH",
                    "city": "Newark",
                    "country": "US",
                    "latitude": 40.7357,
                    "longitude": -74.1724,
                    "storage_capacity_m3": "1000",
                },
                headers=headers,
            ).json()
            client.post(
                "/api/v1/inventory/receive",
                json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 500},
                headers=headers,
            )
            with SessionLocal() as db:
                db.add(
                    Vehicle(
                        organization_id=uuid.UUID(org_id),
                        vehicle_code="VEH-BNCH",
                        vehicle_type="Van",
                        capacity_kg=1500,
                        capacity_m3=25,
                        fuel_efficiency_km_per_litre=8.0,
                        cost_per_km=1.2,
                        status="available",
                        data_source="synthetic",
                    )
                )
                db.commit()

            workloads = [
                ("GET /health", lambda: client.get("/health")),
                (
                    "GET /api/v1/dashboard/summary",
                    lambda: client.get("/api/v1/dashboard/summary", headers=headers),
                ),
                (
                    "POST /api/v1/forecasting/predict (7d)",
                    lambda: client.post(
                        "/api/v1/forecasting/predict",
                        json={"product_id": prod["id"], "horizon_days": 7},
                        headers=headers,
                    ),
                ),
                (
                    "POST /api/v1/predictions/delay",
                    lambda: client.post(
                        "/api/v1/predictions/delay",
                        json={
                            "shipping_mode": "Second Class",
                            "scheduled_shipping_days": 2,
                            "category_name": "Cleats",
                            "customer_segment": "Consumer",
                            "order_region": "Western Europe",
                            "market": "Europe",
                            "order_quantity": 3,
                            "order_value": 180.0,
                        },
                        headers=headers,
                    ),
                ),
                (
                    "POST /api/v1/optimization/routes (2 stops)",
                    lambda: client.post(
                        "/api/v1/optimization/routes",
                        json={
                            "warehouse_id": wh["id"],
                            "stops": [
                                {
                                    "stop_id": "S1",
                                    "label": "NYC",
                                    "latitude": 40.7128,
                                    "longitude": -74.006,
                                    "demand_kg": 100,
                                },
                                {
                                    "stop_id": "S2",
                                    "label": "Brooklyn",
                                    "latitude": 40.6782,
                                    "longitude": -73.9442,
                                    "demand_kg": 150,
                                },
                            ],
                        },
                        headers=headers,
                    ),
                ),
                (
                    "POST /api/v1/simulations",
                    lambda: client.post(
                        "/api/v1/simulations",
                        json={
                            "scenario_name": "Bench Demand Spike",
                            "scenario_type": "demand_increase",
                            "parameters": {"percentage": 20},
                        },
                        headers=headers,
                    ),
                ),
            ]

            for label, fn in workloads:
                # Warm up once
                fn()
                latencies_ms: list[float] = []
                errors = 0
                wall_start = time.perf_counter()

                def _exec(call_fn=fn) -> tuple[float, int]:
                    t0 = time.perf_counter()
                    resp = call_fn()
                    return (time.perf_counter() - t0) * 1000.0, resp.status_code

                with ThreadPoolExecutor(max_workers=concurrency) as pool:
                    for ms, status_code in pool.map(lambda _: _exec(), range(iterations)):
                        latencies_ms.append(ms)
                        if status_code >= 400:
                            errors += 1

                total_sec = max(time.perf_counter() - wall_start, 1e-6)
                sorted_ms = sorted(latencies_ms)
                results.append(
                    {
                        "endpoint": label,
                        "requests": iterations,
                        "concurrency": concurrency,
                        "errors": errors,
                        "error_rate_pct": round((errors / iterations) * 100.0, 2),
                        "mean_ms": round(statistics.mean(sorted_ms), 2),
                        "p50_ms": _percentile(sorted_ms, 50),
                        "p95_ms": _percentile(sorted_ms, 95),
                        "p99_ms": _percentile(sorted_ms, 99),
                        "rps": round(iterations / total_sec, 2),
                    }
                )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark SupplyMesh AI endpoints.")
    parser.add_argument("--iterations", type=int, default=20, help="Requests per endpoint")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent worker threads")
    args = parser.parse_args()

    rows = run_inprocess_benchmark(iterations=args.iterations, concurrency=args.concurrency)
    print(
        f"\nSupplyMesh AI Benchmark (iterations={args.iterations}, concurrency={args.concurrency})"
    )
    print("| Endpoint | Requests | Errors | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | RPS |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        print(
            f"| {row['endpoint']} | {row['requests']} | {row['errors']} | "
            f"{row['mean_ms']} | {row['p50_ms']} | {row['p95_ms']} | "
            f"{row['p99_ms']} | {row['rps']} |"
        )


if __name__ == "__main__":
    main()
