import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.optimization import (
    RouteOptimizeRequest,
    RouteOptimizeResponse,
    RoutePlanOut,
    ShortestPathRequest,
    ShortestPathResponse,
    VehicleOut,
    WarehouseAllocationRequest,
    WarehouseAllocationResponse,
)
from app.services.optimization_service import OptimizationService

router = APIRouter(tags=["Optimization & Logistics"])


@router.get("/vehicles", response_model=list[VehicleOut])
def list_vehicles(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[VehicleOut]:
    return OptimizationService(db).list_vehicles(ctx.organization.id)


@router.post("/optimization/shortest-path", response_model=ShortestPathResponse)
def shortest_path(
    payload: ShortestPathRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.LOGISTICS_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
) -> ShortestPathResponse:
    del ctx
    return OptimizationService(db=None).run_shortest_path(payload)  # type: ignore[arg-type]


@router.post("/optimization/routes", response_model=RouteOptimizeResponse)
def optimize_routes(
    payload: RouteOptimizeRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.LOGISTICS_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> RouteOptimizeResponse:
    return OptimizationService(db).optimize_routes(
        ctx.organization.id,
        ctx.user.id,
        payload,
        is_demo_viewer=(ctx.role == UserRole.DEMO_VIEWER),
    )


@router.get("/optimization/routes", response_model=list[RoutePlanOut])
def list_route_plans(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[RoutePlanOut]:
    return OptimizationService(db).list_route_plans(ctx.organization.id)


@router.get("/optimization/routes/{plan_id}", response_model=RoutePlanOut)
def get_route_plan(
    plan_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> RoutePlanOut:
    return OptimizationService(db).get_route_plan(ctx.organization.id, plan_id)


@router.post("/optimization/warehouse-allocation", response_model=WarehouseAllocationResponse)
def optimize_warehouse_allocation_endpoint(
    payload: WarehouseAllocationRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> WarehouseAllocationResponse:
    return OptimizationService(db).allocate_warehouse(ctx.organization.id, payload)
