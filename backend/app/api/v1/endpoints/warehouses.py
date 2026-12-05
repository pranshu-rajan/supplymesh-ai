import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.warehouses import (
    NearestWarehouseOut,
    WarehouseCreate,
    WarehouseOut,
    WarehouseStockItemOut,
    WarehouseUpdate,
)
from app.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Warehouses"])


@router.get("/warehouses", response_model=list[WarehouseOut])
def list_warehouses(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[WarehouseOut]:
    return WarehouseService(db).list_warehouses(ctx.organization.id)


@router.get("/warehouses/nearest", response_model=list[NearestWarehouseOut])
def nearest_warehouses(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    limit: int = Query(default=3, ge=1, le=20),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[NearestWarehouseOut]:
    return WarehouseService(db).find_nearest(ctx.organization.id, latitude, longitude, limit)


@router.post("/warehouses", response_model=WarehouseOut, status_code=status.HTTP_201_CREATED)
def create_warehouse(
    payload: WarehouseCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.WAREHOUSE_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    return WarehouseService(db).create_warehouse(ctx.organization.id, ctx.user.id, payload)


@router.get("/warehouses/{warehouse_id}", response_model=WarehouseOut)
def get_warehouse(
    warehouse_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    return WarehouseService(db).get_warehouse(ctx.organization.id, warehouse_id)


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseOut)
def update_warehouse(
    warehouse_id: uuid.UUID,
    payload: WarehouseUpdate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.WAREHOUSE_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    return WarehouseService(db).update_warehouse(
        ctx.organization.id, ctx.user.id, warehouse_id, payload
    )


@router.get("/warehouses/{warehouse_id}/inventory", response_model=list[WarehouseStockItemOut])
def get_warehouse_inventory(
    warehouse_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[WarehouseStockItemOut]:
    return WarehouseService(db).list_warehouse_inventory(ctx.organization.id, warehouse_id)
