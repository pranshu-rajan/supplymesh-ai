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
from app.models.operations import Vehicle
from app.optimization.shortest_path import (
    GeoNode,
    astar_shortest_path,
    build_adjacency_list,
    dijkstra_shortest_path,
)
from app.optimization.vehicle_routing import (
    DeliveryStopInput,
    VehicleInput,
    nearest_neighbor_vrp,
    solve_ortools_vrp,
)
from app.optimization.warehouse_allocation import (
    CandidateWarehouse,
    greedy_warehouse_allocation,
    optimize_warehouse_allocation,
)


@pytest.fixture()
def test_setup() -> Generator[tuple[TestClient, sessionmaker], None, None]:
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


def test_dijkstra_and_astar_correctness_and_blockage() -> None:
    nodes = {
        "A": GeoNode("A", 19.0760, 72.8777),
        "B": GeoNode("B", 18.5204, 73.8567),
        "C": GeoNode("C", 19.9975, 73.7898),
        "D": GeoNode("D", 17.3850, 78.4867),
    }
    edges = [("A", "B", 150.0), ("B", "D", 560.0), ("A", "C", 170.0), ("C", "D", 650.0)]
    adj, src = build_adjacency_list(nodes, edges)
    assert src == "custom_road_graph"

    d_res = dijkstra_shortest_path(adj, "A", "D", distance_source=src)
    a_res = astar_shortest_path(adj, nodes, "A", "D", distance_source=src)
    assert d_res.found and a_res.found
    assert d_res.path == ["A", "B", "D"]
    assert a_res.path == ["A", "B", "D"]
    assert d_res.total_distance_km == 710.0
    assert a_res.total_distance_km == 710.0

    # Block edge B -> D; must reroute via C
    adj_blocked, _ = build_adjacency_list(nodes, edges, blocked_edges={("B", "D")})
    reroute = astar_shortest_path(adj_blocked, nodes, "A", "D")
    assert reroute.found
    assert reroute.path == ["A", "C", "D"]
    assert reroute.total_distance_km == 820.0


def test_vrp_feasibility_capacity_and_infeasible_handling() -> None:
    stops = [
        DeliveryStopInput("S1", "Stop 1", 40.80, -74.00, 120.0),
        DeliveryStopInput("S2", "Stop 2", 40.90, -73.90, 140.0),
        DeliveryStopInput("S3", "Stop 3", 40.65, -74.30, 110.0),
    ]
    vehicles = [
        VehicleInput("v1", "VEH-1", 300.0, 1.5, 6.0),
        VehicleInput("v2", "VEH-2", 300.0, 1.5, 6.0),
    ]
    nn = nearest_neighbor_vrp(
        depot_lat=40.7357, depot_lon=-74.1724, stops=stops, vehicles=vehicles
    )
    opt = solve_ortools_vrp(
        depot_lat=40.7357, depot_lon=-74.1724, stops=stops, vehicles=vehicles
    )
    assert nn.solver_status == "feasible"
    assert opt.solver_status == "optimal"
    assert opt.total_distance_km <= nn.total_distance_km + 0.01

    # Infeasible demand > total fleet capacity
    tiny_vehicles = [VehicleInput("v1", "VEH-TINY", 100.0, 1.5, 6.0)]
    inf_res = solve_ortools_vrp(
        depot_lat=40.7357, depot_lon=-74.1724, stops=stops, vehicles=tiny_vehicles
    )
    assert inf_res.solver_status == "infeasible"
    assert len(inf_res.unassigned_stop_ids) == 3


def test_warehouse_allocation_splittable_and_unsplittable() -> None:
    warehouses = [
        CandidateWarehouse("w1", "WH-1", "Hub 1", 40.7, -74.1, 40, 1000, 1.5, "active"),
        CandidateWarehouse("w2", "WH-2", "Hub 2", 34.0, -118.2, 80, 1000, 1.5, "active"),
    ]
    greedy_split = greedy_warehouse_allocation(
        requested_quantity=60,
        dest_latitude=40.8,
        dest_longitude=-74.0,
        warehouses=warehouses,
        allow_splitting=True,
    )
    milp_split = optimize_warehouse_allocation(
        requested_quantity=60,
        dest_latitude=40.8,
        dest_longitude=-74.0,
        warehouses=warehouses,
        allow_splitting=True,
    )
    assert greedy_split.allocated_quantity == 60
    assert milp_split.allocated_quantity == 60

    # Unsplittable: WH-1 has only 40, so must select WH-2 (80)
    milp_single = optimize_warehouse_allocation(
        requested_quantity=60,
        dest_latitude=40.8,
        dest_longitude=-74.0,
        warehouses=warehouses,
        allow_splitting=False,
    )
    assert len(milp_single.assignments) == 1
    assert milp_single.assignments[0].warehouse_code == "WH-2"


def test_optimization_endpoints(test_setup: tuple[TestClient, sessionmaker]) -> None:
    client, SessionMaker = test_setup
    client.post(
        "/api/v1/auth/register",
        json={"email": "log_mgr@example.com", "password": "Password123!", "full_name": "Log"},
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": "log_mgr@example.com", "password": "Password123!"}
    ).json()["access_token"]
    org = client.post(
        "/api/v1/organizations",
        json={"name": "Opt Org", "slug": "opt-org"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org["id"]}

    wh = client.post(
        "/api/v1/warehouses",
        json={
            "name": "East Hub",
            "warehouse_code": "WH-E",
            "city": "Newark",
            "country": "US",
            "latitude": 40.7357,
            "longitude": -74.1724,
            "storage_capacity_m3": "1000",
        },
        headers=headers,
    ).json()
    prod = client.post(
        "/api/v1/products",
        json={"sku": "SKU-OPT", "name": "Opt Item", "unit_price": "50", "unit_cost": "30"},
        headers=headers,
    ).json()
    client.post(
        "/api/v1/inventory/receive",
        json={"warehouse_id": wh["id"], "product_id": prod["id"], "quantity": 100},
        headers=headers,
    )

    with SessionMaker() as db:
        import uuid

        db.add(
            Vehicle(
                organization_id=uuid.UUID(org["id"]),
                vehicle_code="VEH-TEST",
                vehicle_type="Van",
                capacity_kg=1000,
                capacity_m3=20,
                fuel_efficiency_km_per_litre=8,
                cost_per_km=1.2,
                status="available",
                data_source="synthetic",
            )
        )
        db.commit()

    # Shortest path API
    sp_resp = client.post(
        "/api/v1/optimization/shortest-path",
        json={
            "algorithm": "both",
            "origin": "N1",
            "destination": "N3",
            "nodes": [
                {"node_id": "N1", "latitude": 40.73, "longitude": -74.17},
                {"node_id": "N2", "latitude": 40.78, "longitude": -74.05},
                {"node_id": "N3", "latitude": 40.85, "longitude": -73.95},
            ],
            "edges": [
                {"source": "N1", "target": "N2", "distance_km": 12.0},
                {"source": "N2", "target": "N3", "distance_km": 14.0},
            ],
        },
        headers=headers,
    )
    assert sp_resp.status_code == 200
    assert len(sp_resp.json()["results"]) == 2

    # VRP API
    vrp_resp = client.post(
        "/api/v1/optimization/routes",
        json={
            "warehouse_id": wh["id"],
            "stops": [
                {
                    "stop_id": "ST-1",
                    "label": "NYC",
                    "latitude": 40.7128,
                    "longitude": -74.006,
                    "demand_kg": 100,
                },
                {
                    "stop_id": "ST-2",
                    "label": "Brooklyn",
                    "latitude": 40.6782,
                    "longitude": -73.9442,
                    "demand_kg": 150,
                },
            ],
        },
        headers=headers,
    )
    assert vrp_resp.status_code == 200
    plan_id = vrp_resp.json()["route_plan_id"]
    assert plan_id is not None
    assert client.get(f"/api/v1/optimization/routes/{plan_id}", headers=headers).status_code == 200

    # Warehouse allocation API
    alloc_resp = client.post(
        "/api/v1/optimization/warehouse-allocation",
        json={
            "product_id": prod["id"],
            "requested_quantity": 25,
            "dest_latitude": 40.7128,
            "dest_longitude": -74.006,
            "allow_splitting": False,
        },
        headers=headers,
    )
    assert alloc_resp.status_code == 200
    assert alloc_resp.json()["optimized_milp"]["allocated_quantity"] == 25
