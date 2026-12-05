import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.inventory import (
    InventoryAdjustRequest,
    InventoryItemOut,
    InventoryMovementOut,
    InventoryReceiveRequest,
    InventoryTransferRequest,
    ReorderRecommendationOut,
)
from app.services.inventory_service import InventoryService

router = APIRouter(tags=["Inventory"])


@router.get("/inventory", response_model=PaginatedResponse[InventoryItemOut])
def list_inventory(
    warehouse_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryItemOut]:
    return InventoryService(db).list_inventory(
        ctx.organization.id,
        warehouse_id=warehouse_id,
        search=search,
        low_stock_only=low_stock_only,
        page=page,
        page_size=page_size,
    )


@router.get("/inventory/low-stock", response_model=PaginatedResponse[InventoryItemOut])
def list_low_stock(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryItemOut]:
    return InventoryService(db).list_inventory(
        ctx.organization.id, low_stock_only=True, page=page, page_size=page_size
    )


@router.get("/inventory/movements", response_model=PaginatedResponse[InventoryMovementOut])
def list_inventory_movements(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryMovementOut]:
    return InventoryService(db).list_movements(ctx.organization.id, page=page, page_size=page_size)


@router.post("/inventory/receive", response_model=InventoryMovementOut)
def receive_inventory(
    payload: InventoryReceiveRequest,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.WAREHOUSE_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> InventoryMovementOut:
    return InventoryService(db).receive_stock(ctx.organization.id, ctx.user.id, payload)


@router.post("/inventory/transfer", response_model=list[InventoryMovementOut])
def transfer_inventory(
    payload: InventoryTransferRequest,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.WAREHOUSE_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> list[InventoryMovementOut]:
    return InventoryService(db).transfer_stock(ctx.organization.id, ctx.user.id, payload)


@router.post("/inventory/adjust", response_model=InventoryMovementOut)
def adjust_inventory(
    payload: InventoryAdjustRequest,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.WAREHOUSE_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> InventoryMovementOut:
    return InventoryService(db).adjust_stock(ctx.organization.id, ctx.user.id, payload)


@router.get(
    "/inventory/reorder-recommendations", response_model=list[ReorderRecommendationOut]
)
def get_reorder_recommendations(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[ReorderRecommendationOut]:
    return InventoryService(db).get_reorder_recommendations(ctx.organization.id)
