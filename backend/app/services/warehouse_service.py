import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.catalog import Warehouse
from app.repositories.warehouse_repository import WarehouseRepository
from app.schemas.warehouses import (
    NearestWarehouseOut,
    WarehouseCreate,
    WarehouseOut,
    WarehouseStockItemOut,
    WarehouseUpdate,
)
from app.services.audit_service import record_audit_log
from app.services.inventory_math import haversine_km


class WarehouseService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = WarehouseRepository(db)

    def _to_out(
        self,
        wh: Warehouse,
        stats: tuple[Decimal, int, int] = (Decimal("0"), 0, 0),
    ) -> WarehouseOut:
        used_vol, total_units, low_stock_count = stats
        cap = wh.storage_capacity_m3
        util_pct = round(float(used_vol / cap) * 100.0, 2) if cap > 0 else 0.0
        return WarehouseOut(
            id=wh.id,
            organization_id=wh.organization_id,
            name=wh.name,
            warehouse_code=wh.warehouse_code,
            city=wh.city,
            country=wh.country,
            latitude=wh.latitude,
            longitude=wh.longitude,
            storage_capacity_m3=wh.storage_capacity_m3,
            operating_status=wh.operating_status,
            used_volume_m3=used_vol,
            utilization_pct=util_pct,
            total_units_on_hand=total_units,
            low_stock_count=low_stock_count,
            data_source=wh.data_source,
            created_at=wh.created_at,
        )

    def list_warehouses(self, organization_id: uuid.UUID) -> list[WarehouseOut]:
        warehouses = self.repo.list_all(organization_id)
        stats_map = self.repo.get_utilization_stats(organization_id)
        return [self._to_out(w, stats_map.get(w.id, (Decimal("0"), 0, 0))) for w in warehouses]

    def get_warehouse(self, organization_id: uuid.UUID, warehouse_id: uuid.UUID) -> WarehouseOut:
        wh = self.repo.get_by_id(organization_id, warehouse_id)
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        stats_map = self.repo.get_utilization_stats(organization_id)
        return self._to_out(wh, stats_map.get(wh.id, (Decimal("0"), 0, 0)))

    def create_warehouse(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: WarehouseCreate
    ) -> WarehouseOut:
        code = payload.warehouse_code.strip().upper()
        if self.repo.get_by_code(organization_id, code) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Warehouse code already exists in this organization.",
            )
        wh = Warehouse(
            organization_id=organization_id,
            name=payload.name.strip(),
            warehouse_code=code,
            city=payload.city.strip(),
            country=payload.country.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            storage_capacity_m3=payload.storage_capacity_m3,
            operating_status=payload.operating_status,
            data_source="user_entered",
        )
        self.db.add(wh)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="warehouse.created",
            entity_type="warehouse",
            entity_id=wh.id,
            metadata={"warehouse_code": code},
        )
        self.db.commit()
        self.db.refresh(wh)
        return self._to_out(wh)

    def update_warehouse(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        warehouse_id: uuid.UUID,
        payload: WarehouseUpdate,
    ) -> WarehouseOut:
        wh = self.repo.get_by_id(organization_id, warehouse_id)
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        for field in (
            "name",
            "city",
            "country",
            "latitude",
            "longitude",
            "storage_capacity_m3",
            "operating_status",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(wh, field, val.strip() if isinstance(val, str) else val)

        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="warehouse.updated",
            entity_type="warehouse",
            entity_id=wh.id,
        )
        self.db.commit()
        return self.get_warehouse(organization_id, wh.id)

    def list_warehouse_inventory(
        self, organization_id: uuid.UUID, warehouse_id: uuid.UUID
    ) -> list[WarehouseStockItemOut]:
        if self.repo.get_by_id(organization_id, warehouse_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        rows = self.repo.list_warehouse_inventory(organization_id, warehouse_id)
        items: list[WarehouseStockItemOut] = []
        for inv, prod in rows:
            avail = inv.quantity_on_hand - inv.quantity_reserved
            items.append(
                WarehouseStockItemOut(
                    product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.name,
                    quantity_on_hand=inv.quantity_on_hand,
                    quantity_reserved=inv.quantity_reserved,
                    available_stock=avail,
                    reorder_level=prod.reorder_level,
                    is_low_stock=avail <= prod.reorder_level,
                )
            )
        return items

    def find_nearest(
        self, organization_id: uuid.UUID, latitude: float, longitude: float, limit: int = 3
    ) -> list[NearestWarehouseOut]:
        dialect = self.db.bind.dialect.name if self.db.bind else "sqlite"
        if dialect == "postgresql":
            rows = self.repo.find_nearest_postgis(organization_id, latitude, longitude, limit)
            method = "postgis_st_distance"
        else:
            active_warehouses = [
                w for w in self.repo.list_all(organization_id) if w.operating_status == "active"
            ]
            scored = [
                (w, haversine_km(latitude, longitude, w.latitude, w.longitude))
                for w in active_warehouses
            ]
            scored.sort(key=lambda pair: pair[1])
            rows = scored[:limit]
            method = "geodesic_haversine"

        return [
            NearestWarehouseOut(
                warehouse_id=w.id,
                name=w.name,
                warehouse_code=w.warehouse_code,
                city=w.city,
                country=w.country,
                latitude=w.latitude,
                longitude=w.longitude,
                distance_km=dist,
                distance_method=method,
                operating_status=w.operating_status,
            )
            for w, dist in rows
        ]
