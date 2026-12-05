import uuid
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.catalog import Product, Warehouse
from app.models.operations import Inventory


class WarehouseRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, organization_id: uuid.UUID, warehouse_id: uuid.UUID) -> Warehouse | None:
        stmt = select(Warehouse).where(
            Warehouse.organization_id == organization_id, Warehouse.id == warehouse_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_code(self, organization_id: uuid.UUID, code: str) -> Warehouse | None:
        stmt = select(Warehouse).where(
            Warehouse.organization_id == organization_id, Warehouse.warehouse_code == code
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_all(self, organization_id: uuid.UUID) -> list[Warehouse]:
        stmt = (
            select(Warehouse)
            .where(Warehouse.organization_id == organization_id)
            .order_by(Warehouse.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_utilization_stats(
        self, organization_id: uuid.UUID
    ) -> dict[uuid.UUID, tuple[Decimal, int, int]]:
        """Aggregate used volume, total units, and low-stock SKU count per warehouse."""
        stmt = (
            select(
                Inventory.warehouse_id,
                func.coalesce(func.sum(Inventory.quantity_on_hand * Product.volume_m3), 0),
                func.coalesce(func.sum(Inventory.quantity_on_hand), 0),
                func.count(Inventory.id).filter(
                    (Inventory.quantity_on_hand - Inventory.quantity_reserved)
                    <= Product.reorder_level
                ),
            )
            .join(Product, Product.id == Inventory.product_id)
            .where(Inventory.organization_id == organization_id)
            .group_by(Inventory.warehouse_id)
        )
        rows = self.db.execute(stmt).all()
        return {
            row[0]: (Decimal(str(row[1])), int(row[2]), int(row[3]))
            for row in rows
        }

    def list_warehouse_inventory(
        self, organization_id: uuid.UUID, warehouse_id: uuid.UUID
    ) -> list[tuple[Inventory, Product]]:
        stmt = (
            select(Inventory, Product)
            .join(Product, Product.id == Inventory.product_id)
            .where(
                Inventory.organization_id == organization_id,
                Inventory.warehouse_id == warehouse_id,
            )
            .order_by(Product.name.asc())
        )
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def find_nearest_postgis(
        self, organization_id: uuid.UUID, latitude: float, longitude: float, limit: int
    ) -> list[tuple[Warehouse, float]]:
        sql = text(
            """
            SELECT id,
                   ST_Distance(
                       COALESCE(
                           location,
                           ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
                       ),
                       ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
                   ) / 1000.0 AS distance_km
            FROM warehouses
            WHERE organization_id = :org_id AND operating_status = 'active'
            ORDER BY distance_km ASC
            LIMIT :lim
            """
        )
        rows = self.db.execute(
            sql, {"lon": longitude, "lat": latitude, "org_id": str(organization_id), "lim": limit}
        ).all()
        results: list[tuple[Warehouse, float]] = []
        for wh_id, dist_km in rows:
            wh = self.get_by_id(organization_id, uuid.UUID(str(wh_id)))
            if wh is not None:
                results.append((wh, round(float(dist_km), 2)))
        return results
