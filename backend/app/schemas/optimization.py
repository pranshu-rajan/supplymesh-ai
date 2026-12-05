import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ShortestPathNodeInput(BaseModel):
    node_id: str = Field(min_length=1, max_length=64)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class ShortestPathEdgeInput(BaseModel):
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)
    distance_km: float | None = Field(default=None, ge=0)


class ShortestPathRequest(BaseModel):
    algorithm: str = Field(default="astar", pattern=r"^(dijkstra|astar|both)$")
    origin: str = Field(min_length=1, max_length=64)
    destination: str = Field(min_length=1, max_length=64)
    nodes: list[ShortestPathNodeInput] = Field(min_length=2, max_length=100)
    edges: list[ShortestPathEdgeInput] = Field(default_factory=list, max_length=500)
    blocked_edges: list[tuple[str, str]] = Field(default_factory=list)


class ShortestPathOut(BaseModel):
    algorithm: str
    found: bool
    path: list[str]
    total_distance_km: float | None
    nodes_explored: int
    distance_source: str
    message: str


class ShortestPathResponse(BaseModel):
    results: list[ShortestPathOut]


class RouteStopInputSchema(BaseModel):
    stop_id: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    demand_kg: float = Field(gt=0, le=50000)
    time_window_start_min: int | None = Field(default=None, ge=0, le=1440)
    time_window_end_min: int | None = Field(default=None, ge=0, le=1440)


class RouteOptimizeRequest(BaseModel):
    warehouse_id: uuid.UUID
    stops: list[RouteStopInputSchema] = Field(min_length=1, max_length=40)
    vehicle_ids: list[uuid.UUID] | None = None
    use_time_windows: bool = False
    max_route_duration_min: int = Field(default=720, ge=60, le=1440)
    blocked_stop_pairs: list[tuple[int, int]] = Field(default_factory=list)
    save_plan: bool = True
    include_road_geometry: bool = True


class RouteMetricsSummary(BaseModel):
    method: str
    solver_status: str
    distance_source: str
    total_distance_km: float
    estimated_travel_time_min: float
    estimated_fuel_litres: float
    estimated_cost: float
    vehicles_used: int
    avg_vehicle_utilization_pct: float
    unassigned_stop_ids: list[str]
    routes: list[dict[str, Any]]
    message: str


class RouteOptimizeResponse(BaseModel):
    route_plan_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID
    warehouse_name: str
    depot_latitude: float
    depot_longitude: float
    baseline: RouteMetricsSummary
    optimized: RouteMetricsSummary
    distance_savings_pct: float
    cost_savings_pct: float
    distance_disclaimer: str


class WarehouseAllocationRequest(BaseModel):
    product_id: uuid.UUID
    requested_quantity: int = Field(gt=0, le=1000000)
    dest_latitude: float = Field(ge=-90, le=90)
    dest_longitude: float = Field(ge=-180, le=180)
    allow_splitting: bool = True
    transport_rate_per_km: float = Field(default=0.05, gt=0)


class AllocationResultOut(BaseModel):
    method: str
    order_splitting_allowed: bool
    requested_quantity: int
    allocated_quantity: int
    unfulfilled_quantity: int
    estimated_total_cost: float
    assignments: list[dict[str, Any]]
    reasoning: str


class WarehouseAllocationResponse(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    greedy_baseline: AllocationResultOut
    optimized_milp: AllocationResultOut
    cost_savings: float


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_code: str
    vehicle_type: str
    capacity_kg: float
    capacity_m3: float
    fuel_efficiency_km_per_litre: float
    cost_per_km: float
    status: str
    data_source: str


class RoutePlanOut(BaseModel):
    id: uuid.UUID
    warehouse_id: uuid.UUID
    optimization_method: str
    baseline_distance_km: float
    optimized_distance_km: float
    estimated_cost: float
    distance_source: str
    solver_status: str
    created_at: datetime
    stops: list[dict[str, Any]] = []
