import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, SupplierPerformance, SupplierProduct


class SupplierRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, organization_id: uuid.UUID, supplier_id: uuid.UUID) -> Supplier | None:
        stmt = select(Supplier).where(
            Supplier.organization_id == organization_id, Supplier.id == supplier_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_code(self, organization_id: uuid.UUID, code: str) -> Supplier | None:
        stmt = select(Supplier).where(
            Supplier.organization_id == organization_id, Supplier.supplier_code == code
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_paginated(
        self,
        organization_id: uuid.UUID,
        *,
        search: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Supplier], int]:
        base = select(Supplier).where(Supplier.organization_id == organization_id)
        count_q = select(func.count(Supplier.id)).where(
            Supplier.organization_id == organization_id
        )
        if search:
            pat = f"%{search.strip()}%"
            cond = or_(
                Supplier.name.ilike(pat),
                Supplier.supplier_code.ilike(pat),
                Supplier.region.ilike(pat),
            )
            base = base.where(cond)
            count_q = count_q.where(cond)
        if status:
            base = base.where(Supplier.status == status)
            count_q = count_q.where(Supplier.status == status)

        total = int(self.db.execute(count_q).scalar_one())
        items = list(
            self.db.execute(
                base.order_by(Supplier.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return items, total

    def list_performance(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> list[SupplierPerformance]:
        stmt = (
            select(SupplierPerformance)
            .where(
                SupplierPerformance.organization_id == organization_id,
                SupplierPerformance.supplier_id == supplier_id,
            )
            .order_by(SupplierPerformance.period_end.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_latest_scores(self, organization_id: uuid.UUID) -> dict[uuid.UUID, float]:
        stmt = (
            select(SupplierPerformance)
            .where(SupplierPerformance.organization_id == organization_id)
            .order_by(SupplierPerformance.period_end.desc())
        )
        scores: dict[uuid.UUID, float] = {}
        for rec in self.db.execute(stmt).scalars().all():
            if rec.supplier_id not in scores:
                scores[rec.supplier_id] = float(rec.reliability_score)
        return scores

    def list_supplier_products(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> list[tuple[SupplierProduct, Product]]:
        stmt = (
            select(SupplierProduct, Product)
            .join(Product, Product.id == SupplierProduct.product_id)
            .where(
                SupplierProduct.organization_id == organization_id,
                SupplierProduct.supplier_id == supplier_id,
            )
            .order_by(Product.name.asc())
        )
        return [(r[0], r[1]) for r in self.db.execute(stmt).all()]

    def find_alternative_suppliers(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> list[Supplier]:
        prod_ids_subq = (
            select(SupplierProduct.product_id)
            .where(
                SupplierProduct.organization_id == organization_id,
                SupplierProduct.supplier_id == supplier_id,
            )
            .scalar_subquery()
        )
        stmt = (
            select(Supplier)
            .join(SupplierProduct, SupplierProduct.supplier_id == Supplier.id)
            .where(
                Supplier.organization_id == organization_id,
                Supplier.id != supplier_id,
                Supplier.status == "active",
                SupplierProduct.product_id.in_(prod_ids_subq),
            )
            .distinct()
            .limit(5)
        )
        return list(self.db.execute(stmt).scalars().all())
