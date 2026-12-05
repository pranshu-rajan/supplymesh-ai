import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.products import (
    CategoryCreate,
    CategoryOut,
    CsvImportResult,
    ProductCreate,
    ProductOut,
    ProductUpdate,
)
from app.services.product_service import ProductService

router = APIRouter(tags=["Products & Categories"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    return ProductService(db).list_categories(ctx.organization.id)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> CategoryOut:
    return ProductService(db).create_category(ctx.organization.id, ctx.user.id, payload)


@router.get("/products/export")
def export_products_csv(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = ProductService(db).export_csv(ctx.organization.id)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=products.csv"},
    )


@router.post("/products/import", response_model=CsvImportResult)
async def import_products_csv(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> CsvImportResult:
    raw = await file.read()
    return ProductService(db).import_csv(
        ctx.organization.id, ctx.user.id, file.filename or "products.csv", raw
    )


@router.get("/products", response_model=PaginatedResponse[ProductOut])
def list_products(
    search: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProductOut]:
    return ProductService(db).list_products(
        ctx.organization.id,
        search=search,
        category_id=category_id,
        is_active=is_active,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductService(db).create_product(ctx.organization.id, ctx.user.id, payload)


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(
    product_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductService(db).get_product(ctx.organization.id, product_id)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductService(db).update_product(
        ctx.organization.id, ctx.user.id, product_id, payload
    )


@router.delete("/products/{product_id}", response_model=ProductOut)
def archive_product(
    product_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductService(db).archive_product(ctx.organization.id, ctx.user.id, product_id)
