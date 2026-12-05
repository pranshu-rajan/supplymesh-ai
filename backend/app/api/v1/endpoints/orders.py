import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.orders import (
    OrderAllocateRequest,
    OrderCreate,
    OrderOut,
    OrderStatusUpdateRequest,
)
from app.services.order_service import OrderService

router = APIRouter(tags=["Orders"])


@router.get("/orders/export")
def export_orders_csv(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = OrderService(db).export_csv(ctx.organization.id)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=orders.csv"},
    )


@router.get("/orders", response_model=PaginatedResponse[OrderOut])
def list_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    warehouse_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderOut]:
    return OrderService(db).list_orders(
        ctx.organization.id,
        status_filter=status_filter,
        search=search,
        warehouse_id=warehouse_id,
        page=page,
        page_size=page_size,
    )


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER, UserRole.WAREHOUSE_MANAGER
        )
    ),
    db: Session = Depends(get_db),
) -> OrderOut:
    return OrderService(db).create_order(ctx.organization.id, ctx.user.id, payload)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> OrderOut:
    return OrderService(db).get_order(ctx.organization.id, order_id)


@router.post("/orders/{order_id}/allocate", response_model=OrderOut)
def allocate_order(
    order_id: uuid.UUID,
    payload: OrderAllocateRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER, UserRole.WAREHOUSE_MANAGER
        )
    ),
    db: Session = Depends(get_db),
) -> OrderOut:
    return OrderService(db).allocate_order(
        ctx.organization.id, ctx.user.id, order_id, payload.warehouse_id
    )


@router.patch("/orders/{order_id}/status", response_model=OrderOut)
def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
            UserRole.LOGISTICS_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
) -> OrderOut:
    return OrderService(db).update_status(
        ctx.organization.id, ctx.user.id, order_id, payload.status
    )


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> OrderOut:
    return OrderService(db).cancel_order(ctx.organization.id, ctx.user.id, order_id)
