"""Vehicle Routing Problem solvers: Nearest-Neighbor baseline & Google OR-Tools CVRP/VRPTW."""

from __future__ import annotations

from dataclasses import dataclass

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.optimization.shortest_path import haversine_km


@dataclass(frozen=True)
class DeliveryStopInput:
    stop_id: str
    label: str
    latitude: float
    longitude: float
    demand_kg: float
    time_window_start_min: int | None = None
    time_window_end_min: int | None = None
    service_time_min: int = 10


@dataclass(frozen=True)
class VehicleInput:
    vehicle_id: str
    vehicle_code: str
    capacity_kg: float
    cost_per_km: float
    fuel_efficiency_km_per_litre: float


@dataclass(frozen=True)
class VehicleRouteOut:
    vehicle_id: str
    vehicle_code: str
    stops: list[dict]
    route_distance_km: float
    route_duration_min: float
    load_kg: float
    capacity_kg: float
    utilization_pct: float
    estimated_cost: float
    estimated_fuel_litres: float


@dataclass(frozen=True)
class VrpSolution:
    method: str
    solver_status: str
    distance_source: str
    routes: list[VehicleRouteOut]
    total_distance_km: float
    estimated_travel_time_min: float
    estimated_fuel_litres: float
    estimated_cost: float
    vehicles_used: int
    avg_vehicle_utilization_pct: float
    unassigned_stop_ids: list[str]
    message: str


def _build_distance_matrix(
    depot_lat: float,
    depot_lon: float,
    stops: list[DeliveryStopInput],
    road_factor: float = 1.0,
    blocked_pairs: set[tuple[int, int]] | None = None,
) -> list[list[float]]:
    coords = [(depot_lat, depot_lon)] + [(s.latitude, s.longitude) for s in stops]
    n = len(coords)
    blocked = blocked_pairs or set()
    matrix: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if (i, j) in blocked or (j, i) in blocked:
                matrix[i][j] = 100000.0
            else:
                matrix[i][j] = round(
                    haversine_km(coords[i][0], coords[i][1], coords[j][0], coords[j][1])
                    * road_factor,
                    2,
                )
    return matrix


def nearest_neighbor_vrp(
    *,
    depot_lat: float,
    depot_lon: float,
    stops: list[DeliveryStopInput],
    vehicles: list[VehicleInput],
    avg_speed_kmh: float = 50.0,
    blocked_pairs: set[tuple[int, int]] | None = None,
) -> VrpSolution:
    """Feasible greedy Nearest-Neighbor CVRP baseline respecting vehicle capacities."""
    dist_matrix = _build_distance_matrix(depot_lat, depot_lon, stops, blocked_pairs=blocked_pairs)
    unvisited = set(range(1, len(stops) + 1))
    routes: list[VehicleRouteOut] = []

    for veh in vehicles:
        if not unvisited:
            break
        curr_idx = 0
        load = 0.0
        route_dist = 0.0
        route_time = 0.0
        seq_stops: list[dict] = []

        while True:
            feasible = [
                idx
                for idx in unvisited
                if load + stops[idx - 1].demand_kg <= veh.capacity_kg
                and dist_matrix[curr_idx][idx] < 50000.0
            ]
            if not feasible:
                break
            nxt = min(feasible, key=lambda idx: dist_matrix[curr_idx][idx])
            leg_km = dist_matrix[curr_idx][nxt]
            leg_min = (leg_km / avg_speed_kmh) * 60.0 + stops[nxt - 1].service_time_min
            route_dist += leg_km
            route_time += leg_min
            load += stops[nxt - 1].demand_kg
            stop_obj = stops[nxt - 1]
            seq_stops.append(
                {
                    "stop_id": stop_obj.stop_id,
                    "label": stop_obj.label,
                    "latitude": stop_obj.latitude,
                    "longitude": stop_obj.longitude,
                    "demand_kg": stop_obj.demand_kg,
                    "distance_from_previous_km": round(leg_km, 2),
                }
            )
            unvisited.remove(nxt)
            curr_idx = nxt

        if seq_stops:
            return_km = dist_matrix[curr_idx][0]
            route_dist += return_km
            route_time += (return_km / avg_speed_kmh) * 60.0
            fuel = route_dist / max(0.1, veh.fuel_efficiency_km_per_litre)
            cost = route_dist * veh.cost_per_km
            util = (load / veh.capacity_kg) * 100.0 if veh.capacity_kg > 0 else 0.0
            routes.append(
                VehicleRouteOut(
                    vehicle_id=veh.vehicle_id,
                    vehicle_code=veh.vehicle_code,
                    stops=seq_stops,
                    route_distance_km=round(route_dist, 2),
                    route_duration_min=round(route_time, 1),
                    load_kg=round(load, 2),
                    capacity_kg=veh.capacity_kg,
                    utilization_pct=round(util, 2),
                    estimated_cost=round(cost, 2),
                    estimated_fuel_litres=round(fuel, 2),
                )
            )

    unassigned = [stops[idx - 1].stop_id for idx in sorted(unvisited)]
    total_dist = sum(r.route_distance_km for r in routes)
    total_time = sum(r.route_duration_min for r in routes)
    total_fuel = sum(r.estimated_fuel_litres for r in routes)
    total_cost = sum(r.estimated_cost for r in routes)
    avg_util = sum(r.utilization_pct for r in routes) / len(routes) if routes else 0.0

    return VrpSolution(
        method="nearest_neighbor_baseline",
        solver_status="feasible" if not unassigned else "partial",
        distance_source="geodesic_demo_fallback",
        routes=routes,
        total_distance_km=round(total_dist, 2),
        estimated_travel_time_min=round(total_time, 1),
        estimated_fuel_litres=round(total_fuel, 2),
        estimated_cost=round(total_cost, 2),
        vehicles_used=len(routes),
        avg_vehicle_utilization_pct=round(avg_util, 2),
        unassigned_stop_ids=unassigned,
        message=(
            "Baseline Nearest-Neighbor route constructed."
            if not unassigned
            else f"{len(unassigned)} stop(s) unassigned due to vehicle capacity or blocked links."
        ),
    )


def solve_ortools_vrp(
    *,
    depot_lat: float,
    depot_lon: float,
    stops: list[DeliveryStopInput],
    vehicles: list[VehicleInput],
    use_time_windows: bool = False,
    max_route_duration_min: int = 720,
    avg_speed_kmh: float = 50.0,
    time_limit_seconds: int = 5,
    blocked_pairs: set[tuple[int, int]] | None = None,
) -> VrpSolution:
    """Solve Capacitated VRP (and optional VRPTW) via Google OR-Tools."""
    if not stops or not vehicles:
        return VrpSolution(
            method="ortools_vrptw" if use_time_windows else "ortools_cvrp",
            solver_status="infeasible",
            distance_source="geodesic_demo_fallback",
            routes=[],
            total_distance_km=0.0,
            estimated_travel_time_min=0.0,
            estimated_fuel_litres=0.0,
            estimated_cost=0.0,
            vehicles_used=0,
            avg_vehicle_utilization_pct=0.0,
            unassigned_stop_ids=[s.stop_id for s in stops],
            message="At least one delivery stop and one active vehicle are required.",
        )

    total_demand = sum(s.demand_kg for s in stops)
    total_capacity = sum(v.capacity_kg for v in vehicles)
    if total_demand > total_capacity or any(
        s.demand_kg > max(v.capacity_kg for v in vehicles) for s in stops
    ):
        return VrpSolution(
            method="ortools_vrptw" if use_time_windows else "ortools_cvrp",
            solver_status="infeasible",
            distance_source="geodesic_demo_fallback",
            routes=[],
            total_distance_km=0.0,
            estimated_travel_time_min=0.0,
            estimated_fuel_litres=0.0,
            estimated_cost=0.0,
            vehicles_used=0,
            avg_vehicle_utilization_pct=0.0,
            unassigned_stop_ids=[s.stop_id for s in stops],
            message=(
                f"Infeasible capacity: total stop demand ({total_demand:.1f} kg) or a single stop "
                f"exceeds available vehicle capacities (total {total_capacity:.1f} kg)."
            ),
        )

    dist_matrix = _build_distance_matrix(depot_lat, depot_lon, stops, blocked_pairs=blocked_pairs)
    num_locations = len(dist_matrix)
    num_vehicles = len(vehicles)

    manager = pywrapcp.RoutingIndexManager(num_locations, num_vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)

    # Distance in integer meters for exact OR-Tools arc cost
    def distance_callback(from_index: int, to_index: int) -> int:
        f_node = manager.IndexToNode(from_index)
        t_node = manager.IndexToNode(to_index)
        return int(round(dist_matrix[f_node][t_node] * 1000.0))

    transit_cb_idx = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_cb_idx)

    # Capacity constraint (scaled by 10 to preserve 0.1 kg precision)
    demands = [0] + [int(round(s.demand_kg * 10)) for s in stops]
    capacities = [int(round(v.capacity_kg * 10)) for v in vehicles]

    def demand_callback(from_index: int) -> int:
        return demands[manager.IndexToNode(from_index)]

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx, 0, capacities, True, "Capacity"
    )

    # Time dimension (minutes)
    def time_callback(from_index: int, to_index: int) -> int:
        f_node = manager.IndexToNode(from_index)
        t_node = manager.IndexToNode(to_index)
        travel_min = (dist_matrix[f_node][t_node] / avg_speed_kmh) * 60.0
        service_min = stops[f_node - 1].service_time_min if f_node > 0 else 0
        return int(round(travel_min + service_min))

    time_cb_idx = routing.RegisterTransitCallback(time_callback)
    routing.AddDimension(
        time_cb_idx,
        60,  # allow waiting slack up to 60 min
        max_route_duration_min,
        False,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")
    if use_time_windows:
        for idx, stop in enumerate(stops, start=1):
            if stop.time_window_start_min is not None and stop.time_window_end_min is not None:
                routing_idx = manager.NodeToIndex(idx)
                time_dim.CumulVar(routing_idx).SetRange(
                    max(0, stop.time_window_start_min),
                    min(max_route_duration_min, stop.time_window_end_min),
                )

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_params.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_params.time_limit.seconds = time_limit_seconds

    solution = routing.SolveWithParameters(search_params)
    if solution is None:
        return VrpSolution(
            method="ortools_vrptw" if use_time_windows else "ortools_cvrp",
            solver_status="infeasible",
            distance_source="geodesic_demo_fallback",
            routes=[],
            total_distance_km=0.0,
            estimated_travel_time_min=0.0,
            estimated_fuel_litres=0.0,
            estimated_cost=0.0,
            vehicles_used=0,
            avg_vehicle_utilization_pct=0.0,
            unassigned_stop_ids=[s.stop_id for s in stops],
            message=(
                "OR-Tools could not find a feasible route within time-window, duration, "
                "or capacity constraints."
            ),
        )

    routes: list[VehicleRouteOut] = []
    for v_idx, veh in enumerate(vehicles):
        index = routing.Start(v_idx)
        seq_stops: list[dict] = []
        route_dist_km = 0.0
        load_kg = 0.0
        prev_node = 0

        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            if node != 0:
                leg_km = dist_matrix[prev_node][node]
                route_dist_km += leg_km
                stop_obj = stops[node - 1]
                load_kg += stop_obj.demand_kg
                seq_stops.append(
                    {
                        "stop_id": stop_obj.stop_id,
                        "label": stop_obj.label,
                        "latitude": stop_obj.latitude,
                        "longitude": stop_obj.longitude,
                        "demand_kg": stop_obj.demand_kg,
                        "distance_from_previous_km": round(leg_km, 2),
                    }
                )
                prev_node = node
            index = solution.Value(routing.NextVar(index))

        if seq_stops:
            route_dist_km += dist_matrix[prev_node][0]
            route_time_min = float(solution.Min(time_dim.CumulVar(index)))
            fuel = route_dist_km / max(0.1, veh.fuel_efficiency_km_per_litre)
            cost = route_dist_km * veh.cost_per_km
            util = (load_kg / veh.capacity_kg) * 100.0 if veh.capacity_kg > 0 else 0.0
            routes.append(
                VehicleRouteOut(
                    vehicle_id=veh.vehicle_id,
                    vehicle_code=veh.vehicle_code,
                    stops=seq_stops,
                    route_distance_km=round(route_dist_km, 2),
                    route_duration_min=round(route_time_min, 1),
                    load_kg=round(load_kg, 2),
                    capacity_kg=veh.capacity_kg,
                    utilization_pct=round(util, 2),
                    estimated_cost=round(cost, 2),
                    estimated_fuel_litres=round(fuel, 2),
                )
            )

    total_dist = sum(r.route_distance_km for r in routes)
    total_time = sum(r.route_duration_min for r in routes)
    total_fuel = sum(r.estimated_fuel_litres for r in routes)
    total_cost = sum(r.estimated_cost for r in routes)
    avg_util = sum(r.utilization_pct for r in routes) / len(routes) if routes else 0.0

    return VrpSolution(
        method="ortools_vrptw" if use_time_windows else "ortools_cvrp",
        solver_status="optimal",
        distance_source="geodesic_demo_fallback",
        routes=routes,
        total_distance_km=round(total_dist, 2),
        estimated_travel_time_min=round(total_time, 1),
        estimated_fuel_litres=round(total_fuel, 2),
        estimated_cost=round(total_cost, 2),
        vehicles_used=len(routes),
        avg_vehicle_utilization_pct=round(avg_util, 2),
        unassigned_stop_ids=[],
        message="Optimized multi-vehicle route plan computed via Google OR-Tools.",
    )
