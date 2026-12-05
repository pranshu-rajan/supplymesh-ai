"""Warehouse allocation optimization: Greedy baseline vs SciPy MILP/LP solver."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from app.optimization.shortest_path import haversine_km


@dataclass(frozen=True)
class CandidateWarehouse:
    warehouse_id: str
    warehouse_code: str
    name: str
    latitude: float
    longitude: float
    available_stock: int
    remaining_capacity_units: int
    handling_cost_per_unit: float
    operating_status: str


@dataclass(frozen=True)
class AllocationAssignment:
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    allocated_quantity: int
    distance_km: float
    unit_cost: float
    total_cost: float


@dataclass(frozen=True)
class AllocationResult:
    method: str
    order_splitting_allowed: bool
    requested_quantity: int
    allocated_quantity: int
    unfulfilled_quantity: int
    estimated_total_cost: float
    assignments: list[AllocationAssignment]
    reasoning: str


def _effective_cost_per_unit(
    wh: CandidateWarehouse, dest_lat: float, dest_lon: float, transport_rate_per_km: float
) -> tuple[float, float]:
    dist = haversine_km(wh.latitude, wh.longitude, dest_lat, dest_lon)
    transport_cost = dist * transport_rate_per_km
    return round(dist, 2), round(transport_cost + wh.handling_cost_per_unit, 4)


def greedy_warehouse_allocation(
    *,
    requested_quantity: int,
    dest_latitude: float,
    dest_longitude: float,
    warehouses: list[CandidateWarehouse],
    allow_splitting: bool = True,
    transport_rate_per_km: float = 0.05,
) -> AllocationResult:
    """Greedy lowest-cost-first warehouse allocation baseline."""
    eligible = [
        w
        for w in warehouses
        if w.operating_status == "active"
        and min(w.available_stock, w.remaining_capacity_units) > 0
    ]
    scored = []
    for w in eligible:
        dist_km, unit_cost = _effective_cost_per_unit(
            w, dest_latitude, dest_longitude, transport_rate_per_km
        )
        cap = min(w.available_stock, w.remaining_capacity_units)
        scored.append((unit_cost, dist_km, cap, w))
    scored.sort(key=lambda t: t[0])

    assignments: list[AllocationAssignment] = []
    remaining = requested_quantity
    total_cost = 0.0

    if not allow_splitting:
        for unit_cost, dist_km, cap, w in scored:
            if cap >= requested_quantity:
                cost = round(requested_quantity * unit_cost, 2)
                assignments.append(
                    AllocationAssignment(
                        warehouse_id=w.warehouse_id,
                        warehouse_code=w.warehouse_code,
                        warehouse_name=w.name,
                        allocated_quantity=requested_quantity,
                        distance_km=dist_km,
                        unit_cost=round(unit_cost, 2),
                        total_cost=cost,
                    )
                )
                return AllocationResult(
                    method="greedy_baseline",
                    order_splitting_allowed=False,
                    requested_quantity=requested_quantity,
                    allocated_quantity=requested_quantity,
                    unfulfilled_quantity=0,
                    estimated_total_cost=cost,
                    assignments=assignments,
                    reasoning=(
                        f"Selected single lowest-cost eligible hub ({w.warehouse_code}) "
                        "without order splitting."
                    ),
                )
        return AllocationResult(
            method="greedy_baseline",
            order_splitting_allowed=False,
            requested_quantity=requested_quantity,
            allocated_quantity=0,
            unfulfilled_quantity=requested_quantity,
            estimated_total_cost=0.0,
            assignments=[],
            reasoning=(
                "No single active warehouse holds sufficient stock for unsplittable order."
            ),
        )

    for unit_cost, dist_km, cap, w in scored:
        if remaining <= 0:
            break
        take = min(remaining, cap)
        cost = round(take * unit_cost, 2)
        total_cost += cost
        remaining -= take
        assignments.append(
            AllocationAssignment(
                warehouse_id=w.warehouse_id,
                warehouse_code=w.warehouse_code,
                warehouse_name=w.name,
                allocated_quantity=take,
                distance_km=dist_km,
                unit_cost=round(unit_cost, 2),
                total_cost=cost,
            )
        )

    allocated = requested_quantity - remaining
    return AllocationResult(
        method="greedy_baseline",
        order_splitting_allowed=True,
        requested_quantity=requested_quantity,
        allocated_quantity=allocated,
        unfulfilled_quantity=remaining,
        estimated_total_cost=round(total_cost, 2),
        assignments=assignments,
        reasoning=(
            f"Greedy allocation across {len(assignments)} warehouse(s) by ascending unit cost."
        ),
    )


def optimize_warehouse_allocation(
    *,
    requested_quantity: int,
    dest_latitude: float,
    dest_longitude: float,
    warehouses: list[CandidateWarehouse],
    allow_splitting: bool = True,
    transport_rate_per_km: float = 0.05,
    unfulfilled_penalty_per_unit: float = 1000.0,
    split_fixed_penalty: float = 15.0,
) -> AllocationResult:
    """Solve order-to-warehouse allocation using Mixed-Integer Linear Programming (SciPy HiGHS)."""
    eligible = [
        w
        for w in warehouses
        if w.operating_status == "active"
        and min(w.available_stock, w.remaining_capacity_units) > 0
    ]
    if not eligible or requested_quantity <= 0:
        return AllocationResult(
            method="milp_highs",
            order_splitting_allowed=allow_splitting,
            requested_quantity=requested_quantity,
            allocated_quantity=0,
            unfulfilled_quantity=requested_quantity,
            estimated_total_cost=0.0,
            assignments=[],
            reasoning="No eligible active warehouses with available stock.",
        )

    m = len(eligible)
    # Decision variables:
    # q_0..q_{m-1}: integer quantities allocated from each warehouse
    # y_0..y_{m-1}: binary indicator whether warehouse i is used
    # s: integer unfulfilled shortage quantity
    n_vars = 2 * m + 1
    costs_and_dists = [
        _effective_cost_per_unit(w, dest_latitude, dest_longitude, transport_rate_per_km)
        for w in eligible
    ]
    caps = [min(w.available_stock, w.remaining_capacity_units) for w in eligible]

    c = np.zeros(n_vars, dtype=float)
    for i, (_, unit_cost) in enumerate(costs_and_dists):
        c[i] = unit_cost
        c[m + i] = split_fixed_penalty if allow_splitting else 0.0
    c[2 * m] = unfulfilled_penalty_per_unit

    integrality = np.ones(n_vars, dtype=int)
    lb = np.zeros(n_vars, dtype=float)
    ub = np.zeros(n_vars, dtype=float)
    for i in range(m):
        ub[i] = float(caps[i])
        ub[m + i] = 1.0
    ub[2 * m] = float(requested_quantity)

    constraints: list[LinearConstraint] = []

    # 1. Demand satisfaction: sum(q_i) + s == requested_quantity
    a_demand = np.zeros((1, n_vars), dtype=float)
    a_demand[0, :m] = 1.0
    a_demand[0, 2 * m] = 1.0
    constraints.append(LinearConstraint(a_demand, requested_quantity, requested_quantity))

    # 2. Linking constraints: q_i - cap_i * y_i <= 0
    a_link = np.zeros((m, n_vars), dtype=float)
    for i in range(m):
        a_link[i, i] = 1.0
        a_link[i, m + i] = -float(caps[i])
    constraints.append(LinearConstraint(a_link, -np.inf, 0.0))

    # 3. Unsplittable order constraint: sum(y_i) <= 1 when allow_splitting is False
    if not allow_splitting:
        a_split = np.zeros((1, n_vars), dtype=float)
        a_split[0, m : 2 * m] = 1.0
        constraints.append(LinearConstraint(a_split, 0.0, 1.0))

    res = milp(c=c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)
    if not res.success:
        return greedy_warehouse_allocation(
            requested_quantity=requested_quantity,
            dest_latitude=dest_latitude,
            dest_longitude=dest_longitude,
            warehouses=warehouses,
            allow_splitting=allow_splitting,
            transport_rate_per_km=transport_rate_per_km,
        )

    x = res.x
    assignments: list[AllocationAssignment] = []
    allocated_total = 0
    cost_total = 0.0
    for i, w in enumerate(eligible):
        qty = int(round(x[i]))
        if qty <= 0:
            continue
        dist_km, unit_cost = costs_and_dists[i]
        line_cost = round(qty * unit_cost, 2)
        allocated_total += qty
        cost_total += line_cost
        assignments.append(
            AllocationAssignment(
                warehouse_id=w.warehouse_id,
                warehouse_code=w.warehouse_code,
                warehouse_name=w.name,
                allocated_quantity=qty,
                distance_km=dist_km,
                unit_cost=round(unit_cost, 2),
                total_cost=line_cost,
            )
        )

    unfulfilled = max(0, requested_quantity - allocated_total)
    return AllocationResult(
        method="milp_highs",
        order_splitting_allowed=allow_splitting,
        requested_quantity=requested_quantity,
        allocated_quantity=allocated_total,
        unfulfilled_quantity=unfulfilled,
        estimated_total_cost=round(cost_total, 2),
        assignments=assignments,
        reasoning=(
            f"MILP optimization allocated {allocated_total}/{requested_quantity} units across "
            f"{len(assignments)} warehouse(s)"
            + (" (order splitting enabled)." if allow_splitting else " (single-warehouse mode).")
        ),
    )
