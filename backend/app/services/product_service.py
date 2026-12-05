import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product
from app.models.intelligence import ImportJob
from app.repositories.product_repository import ProductRepository
from app.schemas.common import PaginatedResponse
from app.schemas.products import (
    CategoryCreate,
    CategoryOut,
    CsvImportResult,
    ProductCreate,
    ProductOut,
    ProductUpdate,
)
from app.services.audit_service import record_audit_log
from app.utils.csv_utils import generate_sanitized_csv, parse_csv_bytes


class ProductService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = ProductRepository(db)

    def _to_out(self, product: Product, category_name: str | None) -> ProductOut:
        return ProductOut(
            id=product.id,
            organization_id=product.organization_id,
            category_id=product.category_id,
            category_name=category_name,
            sku=product.sku,
            name=product.name,
            description=product.description,
            unit_price=product.unit_price,
            unit_cost=product.unit_cost,
            weight_kg=product.weight_kg,
            volume_m3=product.volume_m3,
            reorder_level=product.reorder_level,
            is_active=product.is_active,
            data_source=product.data_source,
            created_at=product.created_at,
            updated_at=product.updated_at,
        )

    def list_categories(self, organization_id: uuid.UUID) -> list[CategoryOut]:
        return [CategoryOut.model_validate(c) for c in self.repo.list_categories(organization_id)]

    def create_category(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: CategoryCreate
    ) -> CategoryOut:
        if self.repo.get_category_by_name(organization_id, payload.name.strip()) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Category with this name already exists.",
            )
        cat = Category(
            organization_id=organization_id,
            name=payload.name.strip(),
            description=payload.description,
        )
        self.db.add(cat)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="category.created",
            entity_type="category",
            entity_id=cat.id,
        )
        self.db.commit()
        self.db.refresh(cat)
        return CategoryOut.model_validate(cat)

    def list_products(
        self,
        organization_id: uuid.UUID,
        *,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        is_active: bool | None = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[ProductOut]:
        rows, total = self.repo.list_paginated(
            organization_id,
            search=search,
            category_id=category_id,
            is_active=is_active,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        items = [self._to_out(prod, cat_name) for prod, cat_name in rows]
        return PaginatedResponse.create(items, total, page, page_size)

    def get_product(self, organization_id: uuid.UUID, product_id: uuid.UUID) -> ProductOut:
        product = self.repo.get_by_id(organization_id, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        cat_name = None
        if product.category_id:
            cat = self.repo.get_category_by_id(organization_id, product.category_id)
            cat_name = cat.name if cat else None
        return self._to_out(product, cat_name)

    def create_product(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: ProductCreate
    ) -> ProductOut:
        sku_clean = payload.sku.strip().upper()
        if self.repo.get_by_sku(organization_id, sku_clean) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Product SKU already exists in this organization.",
            )
        cat_name = None
        if payload.category_id is not None:
            cat = self.repo.get_category_by_id(organization_id, payload.category_id)
            if cat is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Category not found."
                )
            cat_name = cat.name

        product = Product(
            organization_id=organization_id,
            category_id=payload.category_id,
            sku=sku_clean,
            name=payload.name.strip(),
            description=payload.description,
            unit_price=payload.unit_price,
            unit_cost=payload.unit_cost,
            weight_kg=payload.weight_kg,
            volume_m3=payload.volume_m3,
            reorder_level=payload.reorder_level,
            is_active=True,
            data_source="user_entered",
        )
        self.db.add(product)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="product.created",
            entity_type="product",
            entity_id=product.id,
            metadata={"sku": sku_clean},
        )
        self.db.commit()
        self.db.refresh(product)
        return self._to_out(product, cat_name)

    def update_product(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        product_id: uuid.UUID,
        payload: ProductUpdate,
    ) -> ProductOut:
        product = self.repo.get_by_id(organization_id, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        if payload.category_id is not None:
            cat = self.repo.get_category_by_id(organization_id, payload.category_id)
            if cat is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Category not found."
                )
            product.category_id = payload.category_id
        if payload.name is not None:
            product.name = payload.name.strip()
        if payload.description is not None:
            product.description = payload.description
        if payload.unit_price is not None:
            product.unit_price = payload.unit_price
        if payload.unit_cost is not None:
            product.unit_cost = payload.unit_cost
        if payload.weight_kg is not None:
            product.weight_kg = payload.weight_kg
        if payload.volume_m3 is not None:
            product.volume_m3 = payload.volume_m3
        if payload.reorder_level is not None:
            product.reorder_level = payload.reorder_level
        if payload.is_active is not None:
            product.is_active = payload.is_active

        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="product.updated",
            entity_type="product",
            entity_id=product.id,
        )
        self.db.commit()
        self.db.refresh(product)
        return self.get_product(organization_id, product.id)

    def archive_product(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, product_id: uuid.UUID
    ) -> ProductOut:
        product = self.repo.get_by_id(organization_id, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        product.is_active = False
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="product.archived",
            entity_type="product",
            entity_id=product.id,
        )
        self.db.commit()
        return self.get_product(organization_id, product.id)

    def export_csv(self, organization_id: uuid.UUID) -> str:
        rows, _ = self.repo.list_paginated(organization_id, page=1, page_size=5000)
        headers = [
            "sku",
            "name",
            "category",
            "unit_price",
            "unit_cost",
            "weight_kg",
            "volume_m3",
            "reorder_level",
            "is_active",
        ]
        data = [
            [
                p.sku,
                p.name,
                cat_name or "",
                str(p.unit_price),
                str(p.unit_cost),
                str(p.weight_kg),
                str(p.volume_m3),
                p.reorder_level,
                p.is_active,
            ]
            for p, cat_name in rows
        ]
        return generate_sanitized_csv(headers, data)

    def import_csv(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        file_name: str,
        raw_bytes: bytes,
    ) -> CsvImportResult:
        try:
            rows = parse_csv_bytes(raw_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        errors: list[dict[str, str | int]] = []
        processed = 0
        for row_idx, row in enumerate(rows, start=2):
            sku = (row.get("sku") or "").upper()
            name = row.get("name") or ""
            if not sku or not name:
                errors.append({"row": row_idx, "error": "Missing required sku or name."})
                continue
            try:
                unit_price = Decimal(row.get("unit_price") or "0")
                unit_cost = Decimal(row.get("unit_cost") or "0")
                reorder_level = int(row.get("reorder_level") or "10")
            except Exception:
                errors.append(
                    {"row": row_idx, "error": "Invalid numeric pricing or reorder_level."}
                )
                continue

            if self.repo.get_by_sku(organization_id, sku) is not None:
                errors.append({"row": row_idx, "error": f"Duplicate SKU {sku}."})
                continue

            category_id = None
            cat_name = row.get("category")
            if cat_name:
                cat = self.repo.get_category_by_name(organization_id, cat_name)
                if cat is None:
                    cat = Category(organization_id=organization_id, name=cat_name)
                    self.db.add(cat)
                    self.db.flush()
                category_id = cat.id

            self.db.add(
                Product(
                    organization_id=organization_id,
                    category_id=category_id,
                    sku=sku,
                    name=name,
                    description=row.get("description") or None,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    reorder_level=max(0, reorder_level),
                    data_source="user_entered",
                )
            )
            processed += 1

        job = ImportJob(
            organization_id=organization_id,
            file_name=file_name[:255],
            import_type="products",
            status="completed" if not errors else "completed_with_errors",
            total_rows=len(rows),
            processed_rows=processed,
            error_summary_json={"errors": errors[:50]},
        )
        self.db.add(job)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="product.csv_imported",
            entity_type="import_job",
            entity_id=job.id,
            metadata={"processed": processed, "errors": len(errors)},
        )
        self.db.commit()
        return CsvImportResult(
            import_job_id=job.id,
            status=job.status,
            total_rows=len(rows),
            processed_rows=processed,
            errors=errors[:50],
        )
