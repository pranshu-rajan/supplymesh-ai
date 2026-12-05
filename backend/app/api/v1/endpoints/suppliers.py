import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.suppliers import (
    SupplierCreate,
    SupplierOut,
    SupplierPerformanceOut,
    SupplierProductCreate,
    SupplierProductOut,
    SupplierRiskScoreOut,
    SupplierUpdate,
    SupplierWeightsUpdate,
)
from app.services.supplier_service import SupplierService

router = APIRouter(tags=["Suppliers"])


@router.get("/suppliers", response_model=PaginatedResponse[SupplierOut])
def list_suppliers(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SupplierOut]:
    return SupplierService(db).list_suppliers(
        ctx.organization.id,
        search=search,
        supplier_status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return SupplierService(db).create_supplier(ctx.organization.id, ctx.user.id, payload)


@router.get("/suppliers/weights")
def get_supplier_weights(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return SupplierService(db).get_weights(ctx.organization.id)


@router.put("/suppliers/weights")
def update_supplier_weights(
    payload: SupplierWeightsUpdate,
    ctx: AuthContext = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return SupplierService(db).update_weights(ctx.organization.id, ctx.user.id, payload)


@router.get("/suppliers/{supplier_id}", response_model=SupplierOut)
def get_supplier(
    supplier_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return SupplierService(db).get_supplier(ctx.organization.id, supplier_id)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return SupplierService(db).update_supplier(
        ctx.organization.id, ctx.user.id, supplier_id, payload
    )


@router.get("/suppliers/{supplier_id}/products", response_model=list[SupplierProductOut])
def list_supplier_products(
    supplier_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[SupplierProductOut]:
    return SupplierService(db).list_supplier_products(ctx.organization.id, supplier_id)


@router.post(
    "/suppliers/{supplier_id}/products",
    response_model=SupplierProductOut,
    status_code=status.HTTP_201_CREATED,
)
def link_supplier_product(
    supplier_id: uuid.UUID,
    payload: SupplierProductCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> SupplierProductOut:
    return SupplierService(db).link_supplier_product(ctx.organization.id, supplier_id, payload)


@router.get("/suppliers/{supplier_id}/performance", response_model=list[SupplierPerformanceOut])
def get_supplier_performance(
    supplier_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[SupplierPerformanceOut]:
    return SupplierService(db).get_performance(ctx.organization.id, supplier_id)


@router.get("/suppliers/{supplier_id}/risk-score", response_model=SupplierRiskScoreOut)
def get_supplier_risk_score(
    supplier_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> SupplierRiskScoreOut:
    return SupplierService(db).get_risk_score(ctx.organization.id, supplier_id)
