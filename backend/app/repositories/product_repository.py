import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product


class ProductRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_categories(self, organization_id: uuid.UUID) -> list[Category]:
        stmt = (
            select(Category)
            .where(Category.organization_id == organization_id)
            .order_by(Category.name.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_category_by_id(
        self, organization_id: uuid.UUID, category_id: uuid.UUID
    ) -> Category | None:
        stmt = select(Category).where(
            Category.organization_id == organization_id, Category.id == category_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_category_by_name(self, organization_id: uuid.UUID, name: str) -> Category | None:
        stmt = select(Category).where(
            Category.organization_id == organization_id, func.lower(Category.name) == name.lower()
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id(self, organization_id: uuid.UUID, product_id: uuid.UUID) -> Product | None:
        stmt = select(Product).where(
            Product.organization_id == organization_id, Product.id == product_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_sku(self, organization_id: uuid.UUID, sku: str) -> Product | None:
        stmt = select(Product).where(
            Product.organization_id == organization_id, Product.sku == sku
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_paginated(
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
    ) -> tuple[list[tuple[Product, str | None]], int]:
        sort_columns = {
            "name": Product.name,
            "sku": Product.sku,
            "unit_price": Product.unit_price,
            "reorder_level": Product.reorder_level,
            "created_at": Product.created_at,
        }
        order_col = sort_columns.get(sort_by, Product.created_at)
        order_expr = order_col.asc() if sort_dir == "asc" else order_col.desc()

        base = (
            select(Product, Category.name.label("category_name"))
            .outerjoin(Category, Product.category_id == Category.id)
            .where(Product.organization_id == organization_id)
        )
        count_q = select(func.count(Product.id)).where(Product.organization_id == organization_id)

        if search:
            like_pattern = f"%{search.strip()}%"
            cond = or_(Product.sku.ilike(like_pattern), Product.name.ilike(like_pattern))
            base = base.where(cond)
            count_q = count_q.where(cond)
        if category_id is not None:
            base = base.where(Product.category_id == category_id)
            count_q = count_q.where(Product.category_id == category_id)
        if is_active is not None:
            base = base.where(Product.is_active == is_active)
            count_q = count_q.where(Product.is_active == is_active)

        total = int(self.db.execute(count_q).scalar_one())
        rows = self.db.execute(
            base.order_by(order_expr).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return [(row[0], row[1]) for row in rows], total
