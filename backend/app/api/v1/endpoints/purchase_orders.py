import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.purchase_orders import (
    PurchaseOrderCreate,
    PurchaseOrderOut,
    PurchaseOrderReceiveRequest,
)
from app.services.purchase_order_service import PurchaseOrderService

router = APIRouter(tags=["Purchase Orders"])


@router.get("/purchase-orders", response_model=PaginatedResponse[PurchaseOrderOut])
def list_purchase_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PurchaseOrderOut]:
    return PurchaseOrderService(db).list_purchase_orders(
        ctx.organization.id, page=page, page_size=page_size
    )


@router.post(
    "/purchase-orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED
)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return PurchaseOrderService(db).create_purchase_order(ctx.organization.id, ctx.user.id, payload)


@router.get("/purchase-orders/{po_id}", response_model=PurchaseOrderOut)
def get_purchase_order(
    po_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return PurchaseOrderService(db).get_purchase_order(ctx.organization.id, po_id)


@router.post("/purchase-orders/{po_id}/receive", response_model=PurchaseOrderOut)
def receive_purchase_order(
    po_id: uuid.UUID,
    payload: PurchaseOrderReceiveRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER, UserRole.WAREHOUSE_MANAGER
        )
    ),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return PurchaseOrderService(db).receive_purchase_order(
        ctx.organization.id, ctx.user.id, po_id, payload
    )
