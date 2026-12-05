import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Warehouse
from app.models.intelligence import RoutePlan, RouteStop
from app.models.operations import Inventory, Vehicle
from app.optimization.shortest_path import (
    GeoNode,
    astar_shortest_path,
    build_adjacency_list,
    dijkstra_shortest_path,
)
from app.optimization.vehicle_routing import (
    DeliveryStopInput,
    VehicleInput,
    VrpSolution,
    nearest_neighbor_vrp,
    solve_ortools_vrp,
)
from app.optimization.warehouse_allocation import (
    AllocationResult,
    CandidateWarehouse,
    greedy_warehouse_allocation,
    optimize_warehouse_allocation,
)
from app.schemas.optimization import (
    AllocationResultOut,
    RouteMetricsSummary,
    RouteOptimizeRequest,
    RouteOptimizeResponse,
    RoutePlanOut,
    ShortestPathOut,
    ShortestPathRequest,
    ShortestPathResponse,
    VehicleOut,
    WarehouseAllocationRequest,
    WarehouseAllocationResponse,
)
from app.services.audit_service import record_audit_log
from app.services.external_intel_service import fetch_road_route_geometry


def _vrp_to_schema(sol: VrpSolution) -> RouteMetricsSummary:
    return RouteMetricsSummary(
        method=sol.method,
        solver_status=sol.solver_status,
        distance_source=sol.distance_source,
        total_distance_km=sol.total_distance_km,
        estimated_travel_time_min=sol.estimated_travel_time_min,
        estimated_fuel_litres=sol.estimated_fuel_litres,
        estimated_cost=sol.estimated_cost,
        vehicles_used=sol.vehicles_used,
        avg_vehicle_utilization_pct=sol.avg_vehicle_utilization_pct,
        unassigned_stop_ids=sol.unassigned_stop_ids,
        routes=[
            {
                "vehicle_id": r.vehicle_id,
                "vehicle_code": r.vehicle_code,
                "stops": r.stops,
                "route_distance_km": r.route_distance_km,
                "route_duration_min": r.route_duration_min,
                "load_kg": r.load_kg,
                "capacity_kg": r.capacity_kg,
                "utilization_pct": r.utilization_pct,
                "estimated_cost": r.estimated_cost,
                "estimated_fuel_litres": r.estimated_fuel_litres,
            }
            for r in sol.routes
        ],
        message=sol.message,
    )


def _alloc_to_schema(res: AllocationResult) -> AllocationResultOut:
    return AllocationResultOut(
        method=res.method,
        order_splitting_allowed=res.order_splitting_allowed,
        requested_quantity=res.requested_quantity,
        allocated_quantity=res.allocated_quantity,
        unfulfilled_quantity=res.unfulfilled_quantity,
        estimated_total_cost=res.estimated_total_cost,
        assignments=[
            {
                "warehouse_id": a.warehouse_id,
                "warehouse_code": a.warehouse_code,
                "warehouse_name": a.warehouse_name,
                "allocated_quantity": a.allocated_quantity,
                "distance_km": a.distance_km,
                "unit_cost": a.unit_cost,
                "total_cost": a.total_cost,
            }
            for a in res.assignments
        ],
        reasoning=res.reasoning,
    )


class OptimizationService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_vehicles(self, organization_id: uuid.UUID) -> list[VehicleOut]:
        rows = (
            self.db.execute(
                select(Vehicle)
                .where(Vehicle.organization_id == organization_id)
                .order_by(Vehicle.vehicle_code.asc())
            )
            .scalars()
            .all()
        )
        return [
            VehicleOut(
                id=v.id,
                vehicle_code=v.vehicle_code,
                vehicle_type=v.vehicle_type,
                capacity_kg=float(v.capacity_kg),
                capacity_m3=float(v.capacity_m3),
                fuel_efficiency_km_per_litre=float(v.fuel_efficiency_km_per_litre),
                cost_per_km=float(v.cost_per_km),
                status=v.status,
                data_source=v.data_source,
            )
            for v in rows
        ]

    def run_shortest_path(self, payload: ShortestPathRequest) -> ShortestPathResponse:
        nodes = {
            n.node_id: GeoNode(n.node_id, n.latitude, n.longitude) for n in payload.nodes
        }
        edges = [(e.source, e.target, e.distance_km) for e in payload.edges]
        blocked = set(payload.blocked_edges)
        adj, dist_source = build_adjacency_list(nodes, edges, blocked_edges=blocked)

        outputs: list[ShortestPathOut] = []
        if payload.algorithm in {"dijkstra", "both"}:
            res = dijkstra_shortest_path(
                adj,
                payload.origin,
                payload.destination,
                distance_source=dist_source,
                blocked_edges=payload.blocked_edges,
            )
            outputs.append(
                ShortestPathOut(
                    algorithm=res.algorithm,
                    found=res.found,
                    path=res.path,
                    total_distance_km=res.total_distance_km,
                    nodes_explored=res.nodes_explored,
                    distance_source=res.distance_source,
                    message=res.message,
                )
            )
        if payload.algorithm in {"astar", "both"}:
            res = astar_shortest_path(
                adj,
                nodes,
                payload.origin,
                payload.destination,
                distance_source=dist_source,
                blocked_edges=payload.blocked_edges,
            )
            outputs.append(
                ShortestPathOut(
                    algorithm=res.algorithm,
                    found=res.found,
                    path=res.path,
                    total_distance_km=res.total_distance_km,
                    nodes_explored=res.nodes_explored,
                    distance_source=res.distance_source,
                    message=res.message,
                )
            )
        return ShortestPathResponse(results=outputs)

    def optimize_routes(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        payload: RouteOptimizeRequest,
        *,
        is_demo_viewer: bool = False,
    ) -> RouteOptimizeResponse:
        wh = self.db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == organization_id,
                Warehouse.id == payload.warehouse_id,
            )
        ).scalar_one_or_none()
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )

        veh_stmt = select(Vehicle).where(
            Vehicle.organization_id == organization_id, Vehicle.status == "available"
        )
        if payload.vehicle_ids:
            veh_stmt = veh_stmt.where(Vehicle.id.in_(payload.vehicle_ids))
        veh_rows = list(self.db.execute(veh_stmt).scalars().all())

        # If org has no vehicles registered yet, fail clearly instead of inventing ghost fleet
        if not veh_rows:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No available vehicles found for this organization.",
            )

        vehicles = [
            VehicleInput(
                vehicle_id=str(v.id),
                vehicle_code=v.vehicle_code,
                capacity_kg=float(v.capacity_kg),
                cost_per_km=float(v.cost_per_km),
                fuel_efficiency_km_per_litre=float(v.fuel_efficiency_km_per_litre),
            )
            for v in veh_rows
        ]
        stops = [
            DeliveryStopInput(
                stop_id=s.stop_id,
                label=s.label,
                latitude=s.latitude,
                longitude=s.longitude,
                demand_kg=s.demand_kg,
                time_window_start_min=s.time_window_start_min,
                time_window_end_min=s.time_window_end_min,
            )
            for s in payload.stops
        ]
        blocked = set(payload.blocked_stop_pairs)

        baseline = nearest_neighbor_vrp(
            depot_lat=wh.latitude,
            depot_lon=wh.longitude,
            stops=stops,
            vehicles=vehicles,
            blocked_pairs=blocked,
        )
        optimized = solve_ortools_vrp(
            depot_lat=wh.latitude,
            depot_lon=wh.longitude,
            stops=stops,
            vehicles=vehicles,
            use_time_windows=payload.use_time_windows,
            max_route_duration_min=payload.max_route_duration_min,
            blocked_pairs=blocked,
        )

        # Calculate savings only when both baseline and optimized are feasible
        dist_savings = 0.0
        cost_savings = 0.0
        if (
            baseline.total_distance_km > 0
            and optimized.solver_status == "optimal"
            and not baseline.unassigned_stop_ids
        ):
            dist_diff = baseline.total_distance_km - optimized.total_distance_km
            dist_savings = round((dist_diff / baseline.total_distance_km) * 100.0, 2)
            if baseline.estimated_cost > 0:
                cost_savings = round(
                    ((baseline.estimated_cost - optimized.estimated_cost) / baseline.estimated_cost)
                    * 100.0,
                    2,
                )

        plan_id: uuid.UUID | None = None
        if payload.save_plan and not is_demo_viewer:
            plan = RoutePlan(
                organization_id=organization_id,
                warehouse_id=wh.id,
                optimization_method=optimized.method,
                baseline_distance_km=Decimal(str(baseline.total_distance_km)),
                optimized_distance_km=Decimal(str(optimized.total_distance_km)),
                estimated_cost=Decimal(str(optimized.estimated_cost)),
                distance_source=optimized.distance_source,
                solver_status=optimized.solver_status,
            )
            self.db.add(plan)
            self.db.flush()
            seq = 1
            for route in optimized.routes:
                vid = uuid.UUID(route.vehicle_id)
                for st in route.stops:
                    self.db.add(
                        RouteStop(
                            organization_id=organization_id,
                            route_plan_id=plan.id,
                            vehicle_id=vid,
                            shipment_id=None,
                            stop_sequence=seq,
                            latitude=Decimal(str(st["latitude"])),
                            longitude=Decimal(str(st["longitude"])),
                            distance_from_previous_km=Decimal(
                                str(st["distance_from_previous_km"])
                            ),
                        )
                    )
                    seq += 1
            record_audit_log(
                self.db,
                organization_id=organization_id,
                user_id=actor_id,
                action="route_plan.generated",
                entity_type="route_plan",
                entity_id=plan.id,
                metadata={"solver_status": optimized.solver_status},
            )
            self.db.commit()
            plan_id = plan.id

        optimized_schema = _vrp_to_schema(optimized)
        used_real_roads = False
        if payload.include_road_geometry and optimized_schema.routes:
            for route in optimized_schema.routes:
                waypoints = (
                    [(wh.latitude, wh.longitude)]
                    + [(float(st["latitude"]), float(st["longitude"])) for st in route["stops"]]
                    + [(wh.latitude, wh.longitude)]
                )
                road_geo = fetch_road_route_geometry(waypoints)
                if road_geo and road_geo.get("geometry"):
                    route["road_geometry"] = road_geo["geometry"]
                    route["road_distance_km"] = road_geo["road_distance_km"]
                    route["road_duration_min"] = road_geo["road_duration_min"]
                    optimized_schema.distance_source = str(road_geo["distance_source"])
                    used_real_roads = True

        disclaimer = (
            "Solver stop optimization uses geodesic Haversine distances; map polylines and "
            "driving durations are enriched with live OpenRouteService/OSRM road-network geometry."
            if used_real_roads
            else "Distances computed via geodesic Haversine fallback (not actual road network "
            "driving distances unless an OpenStreetMap road graph is supplied)."
        )

        return RouteOptimizeResponse(
            route_plan_id=plan_id,
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            depot_latitude=wh.latitude,
            depot_longitude=wh.longitude,
            baseline=_vrp_to_schema(baseline),
            optimized=optimized_schema,
            distance_savings_pct=dist_savings,
            cost_savings_pct=cost_savings,
            distance_disclaimer=disclaimer,
        )

    def get_route_plan(self, organization_id: uuid.UUID, plan_id: uuid.UUID) -> RoutePlanOut:
        plan = self.db.execute(
            select(RoutePlan).where(
                RoutePlan.organization_id == organization_id, RoutePlan.id == plan_id
            )
        ).scalar_one_or_none()
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Route plan not found."
            )
        stops = (
            self.db.execute(
                select(RouteStop)
                .where(
                    RouteStop.organization_id == organization_id,
                    RouteStop.route_plan_id == plan.id,
                )
                .order_by(RouteStop.stop_sequence.asc())
            )
            .scalars()
            .all()
        )
        return RoutePlanOut(
            id=plan.id,
            warehouse_id=plan.warehouse_id,
            optimization_method=plan.optimization_method,
            baseline_distance_km=float(plan.baseline_distance_km),
            optimized_distance_km=float(plan.optimized_distance_km),
            estimated_cost=float(plan.estimated_cost),
            distance_source=plan.distance_source,
            solver_status=plan.solver_status,
            created_at=plan.created_at,
            stops=[
                {
                    "stop_sequence": s.stop_sequence,
                    "vehicle_id": str(s.vehicle_id) if s.vehicle_id else None,
                    "latitude": float(s.latitude),
                    "longitude": float(s.longitude),
                    "distance_from_previous_km": float(s.distance_from_previous_km),
                }
                for s in stops
            ],
        )

    def list_route_plans(self, organization_id: uuid.UUID) -> list[RoutePlanOut]:
        plans = (
            self.db.execute(
                select(RoutePlan)
                .where(RoutePlan.organization_id == organization_id)
                .order_by(RoutePlan.created_at.desc())
                .limit(25)
            )
            .scalars()
            .all()
        )
        return [
            RoutePlanOut(
                id=p.id,
                warehouse_id=p.warehouse_id,
                optimization_method=p.optimization_method,
                baseline_distance_km=float(p.baseline_distance_km),
                optimized_distance_km=float(p.optimized_distance_km),
                estimated_cost=float(p.estimated_cost),
                distance_source=p.distance_source,
                solver_status=p.solver_status,
                created_at=p.created_at,
            )
            for p in plans
        ]

    def allocate_warehouse(
        self, organization_id: uuid.UUID, payload: WarehouseAllocationRequest
    ) -> WarehouseAllocationResponse:
        prod = self.db.execute(
            select(Product).where(
                Product.organization_id == organization_id, Product.id == payload.product_id
            )
        ).scalar_one_or_none()
        if prod is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        wh_rows = self.db.execute(
            select(Warehouse, Inventory)
            .outerjoin(
                Inventory,
                (Inventory.warehouse_id == Warehouse.id)
                & (Inventory.product_id == prod.id),
            )
            .where(Warehouse.organization_id == organization_id)
        ).all()

        candidates: list[CandidateWarehouse] = []
        for wh, inv in wh_rows:
            avail = max(0, (inv.quantity_on_hand - inv.quantity_reserved)) if inv else 0
            unit_vol = float(prod.volume_m3) if float(prod.volume_m3) > 0 else 0.02
            cap_units = max(avail, int(float(wh.storage_capacity_m3) / unit_vol))
            candidates.append(
                CandidateWarehouse(
                    warehouse_id=str(wh.id),
                    warehouse_code=wh.warehouse_code,
                    name=wh.name,
                    latitude=wh.latitude,
                    longitude=wh.longitude,
                    available_stock=avail,
                    remaining_capacity_units=cap_units,
                    handling_cost_per_unit=1.50,
                    operating_status=wh.operating_status,
                )
            )

        greedy = greedy_warehouse_allocation(
            requested_quantity=payload.requested_quantity,
            dest_latitude=payload.dest_latitude,
            dest_longitude=payload.dest_longitude,
            warehouses=candidates,
            allow_splitting=payload.allow_splitting,
            transport_rate_per_km=payload.transport_rate_per_km,
        )
        milp_res = optimize_warehouse_allocation(
            requested_quantity=payload.requested_quantity,
            dest_latitude=payload.dest_latitude,
            dest_longitude=payload.dest_longitude,
            warehouses=candidates,
            allow_splitting=payload.allow_splitting,
            transport_rate_per_km=payload.transport_rate_per_km,
        )
        savings = round(greedy.estimated_total_cost - milp_res.estimated_total_cost, 2)
        return WarehouseAllocationResponse(
            product_id=prod.id,
            sku=prod.sku,
            product_name=prod.name,
            greedy_baseline=_alloc_to_schema(greedy),
            optimized_milp=_alloc_to_schema(milp_res),
            cost_savings=max(0.0, savings),
        )
