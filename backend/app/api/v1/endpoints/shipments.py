import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.shipments import (
    ShipmentCreate,
    ShipmentEventCreate,
    ShipmentEventOut,
    ShipmentOut,
    ShipmentStatusUpdate,
)
from app.services.shipment_service import ShipmentService

router = APIRouter(tags=["Shipments"])


@router.get("/shipments", response_model=PaginatedResponse[ShipmentOut])
def list_shipments(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ShipmentOut]:
    return ShipmentService(db).list_shipments(
        ctx.organization.id, status_filter=status_filter, page=page, page_size=page_size
    )


@router.post("/shipments", response_model=ShipmentOut, status_code=status.HTTP_201_CREATED)
def create_shipment(
    payload: ShipmentCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.LOGISTICS_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return ShipmentService(db).create_shipment(ctx.organization.id, ctx.user.id, payload)


@router.get("/shipments/{shipment_id}", response_model=ShipmentOut)
def get_shipment(
    shipment_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return ShipmentService(db).get_shipment(ctx.organization.id, shipment_id)


@router.patch("/shipments/{shipment_id}/status", response_model=ShipmentOut)
def update_shipment_status(
    shipment_id: uuid.UUID,
    payload: ShipmentStatusUpdate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.LOGISTICS_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return ShipmentService(db).update_status(
        ctx.organization.id, ctx.user.id, shipment_id, payload
    )


@router.post(
    "/shipments/{shipment_id}/events",
    response_model=ShipmentEventOut,
    status_code=status.HTTP_201_CREATED,
)
def add_shipment_event(
    shipment_id: uuid.UUID,
    payload: ShipmentEventCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.LOGISTICS_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ShipmentEventOut:
    return ShipmentService(db).add_event(ctx.organization.id, shipment_id, payload)
