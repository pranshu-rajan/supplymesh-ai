import math
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, SupplierProduct, Warehouse
from app.models.enums import MovementType
from app.models.intelligence import DemandHistory
from app.models.operations import (
    Inventory,
    InventoryMovement,
    PurchaseOrder,
    PurchaseOrderItem,
)
from app.schemas.common import PaginatedResponse
from app.schemas.inventory import (
    InventoryAdjustRequest,
    InventoryItemOut,
    InventoryMovementOut,
    InventoryReceiveRequest,
    InventoryTransferRequest,
    ReorderRecommendationOut,
)
from app.services.audit_service import record_audit_log
from app.services.inventory_math import compute_inventory_metrics


class InventoryService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _validate_warehouse_and_product(
        self, organization_id: uuid.UUID, warehouse_id: uuid.UUID, product_id: uuid.UUID
    ) -> tuple[Warehouse, Product]:
        wh = self.db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == organization_id, Warehouse.id == warehouse_id
            )
        ).scalar_one_or_none()
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        prod = self.db.execute(
            select(Product).where(
                Product.organization_id == organization_id, Product.id == product_id
            )
        ).scalar_one_or_none()
        if prod is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        return wh, prod

    def _get_or_create_inventory_locked(
        self, organization_id: uuid.UUID, warehouse_id: uuid.UUID, product_id: uuid.UUID
    ) -> Inventory:
        stmt = select(Inventory).where(
            Inventory.organization_id == organization_id,
            Inventory.warehouse_id == warehouse_id,
            Inventory.product_id == product_id,
        )
        if self.db.bind and self.db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        inv = self.db.execute(stmt).scalar_one_or_none()
        if inv is None:
            inv = Inventory(
                organization_id=organization_id,
                warehouse_id=warehouse_id,
                product_id=product_id,
                quantity_on_hand=0,
                quantity_reserved=0,
            )
            self.db.add(inv)
            self.db.flush()
        return inv

    def _check_idempotency(
        self, organization_id: uuid.UUID, idempotency_key: str | None
    ) -> InventoryMovement | None:
        if not idempotency_key:
            return None
        return self.db.execute(
            select(InventoryMovement).where(
                InventoryMovement.organization_id == organization_id,
                InventoryMovement.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()

    def _get_incoming_po_map(
        self, organization_id: uuid.UUID
    ) -> dict[tuple[uuid.UUID, uuid.UUID], int]:
        stmt = (
            select(
                PurchaseOrder.warehouse_id,
                PurchaseOrderItem.product_id,
                func.sum(PurchaseOrderItem.ordered_quantity - PurchaseOrderItem.received_quantity),
            )
            .join(PurchaseOrderItem, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
            .where(
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.status.in_(["ordered", "confirmed", "partially_received"]),
            )
            .group_by(PurchaseOrder.warehouse_id, PurchaseOrderItem.product_id)
        )
        return {(row[0], row[1]): max(0, int(row[2] or 0)) for row in self.db.execute(stmt).all()}

    def _get_demand_stats_map(
        self, organization_id: uuid.UUID
    ) -> dict[uuid.UUID, tuple[float, float]]:
        cutoff = date.today() - timedelta(days=90)
        stmt = select(
            DemandHistory.product_id,
            DemandHistory.observed_quantity,
        ).where(
            DemandHistory.organization_id == organization_id,
            DemandHistory.demand_date >= cutoff,
        )
        buckets: dict[uuid.UUID, list[float]] = {}
        for prod_id, qty in self.db.execute(stmt).all():
            buckets.setdefault(prod_id, []).append(float(qty))
        stats: dict[uuid.UUID, tuple[float, float]] = {}
        for prod_id, vals in buckets.items():
            mean = sum(vals) / len(vals)
            var = sum((x - mean) ** 2 for x in vals) / max(1, len(vals) - 1)
            stats[prod_id] = (mean, math.sqrt(var))
        return stats

    def _build_item_out(
        self,
        inv: Inventory,
        wh: Warehouse,
        prod: Product,
        incoming: int,
        demand_stats: tuple[float, float],
    ) -> InventoryItemOut:
        avg_daily, std_daily = demand_stats
        metrics = compute_inventory_metrics(
            quantity_on_hand=inv.quantity_on_hand,
            quantity_reserved=inv.quantity_reserved,
            incoming_quantity=incoming,
            avg_daily_demand=avg_daily,
            daily_demand_std=std_daily,
            lead_time_days=7,
            fallback_reorder_level=prod.reorder_level,
            unit_cost=float(prod.unit_cost),
        )
        stockout_date: date | None = None
        if avg_daily > 0 and metrics.available_stock >= 0:
            days_left = math.floor(metrics.available_stock / avg_daily)
            if days_left <= 90:
                stockout_date = date.today() + timedelta(days=days_left)

        is_low = metrics.inventory_position <= metrics.reorder_point
        is_overstock = metrics.available_stock > max(metrics.reorder_point * 4, 200)
        return InventoryItemOut(
            id=inv.id,
            organization_id=inv.organization_id,
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            warehouse_code=wh.warehouse_code,
            product_id=prod.id,
            sku=prod.sku,
            product_name=prod.name,
            quantity_on_hand=inv.quantity_on_hand,
            quantity_reserved=inv.quantity_reserved,
            available_stock=metrics.available_stock,
            incoming_quantity=incoming,
            inventory_position=metrics.inventory_position,
            reorder_point=metrics.reorder_point,
            safety_stock=metrics.safety_stock,
            eoq=metrics.eoq,
            is_low_stock=is_low,
            is_overstock=is_overstock,
            projected_stockout_date=stockout_date,
            assumptions=metrics.assumptions,
            updated_at=inv.updated_at,
        )

    def list_inventory(
        self,
        organization_id: uuid.UUID,
        *,
        warehouse_id: uuid.UUID | None = None,
        search: str | None = None,
        low_stock_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[InventoryItemOut]:
        stmt = (
            select(Inventory, Warehouse, Product)
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .join(Product, Product.id == Inventory.product_id)
            .where(Inventory.organization_id == organization_id)
        )
        if warehouse_id is not None:
            stmt = stmt.where(Inventory.warehouse_id == warehouse_id)
        if search:
            pat = f"%{search.strip()}%"
            stmt = stmt.where(Product.name.ilike(pat) | Product.sku.ilike(pat))
        stmt = stmt.order_by(Warehouse.name.asc(), Product.name.asc())

        rows = self.db.execute(stmt).all()
        incoming_map = self._get_incoming_po_map(organization_id)
        demand_map = self._get_demand_stats_map(organization_id)

        all_items: list[InventoryItemOut] = []
        for inv, wh, prod in rows:
            item = self._build_item_out(
                inv,
                wh,
                prod,
                incoming_map.get((wh.id, prod.id), 0),
                demand_map.get(prod.id, (0.0, 0.0)),
            )
            if low_stock_only and not item.is_low_stock:
                continue
            all_items.append(item)

        total = len(all_items)
        start = (page - 1) * page_size
        page_items = all_items[start : start + page_size]
        return PaginatedResponse.create(page_items, total, page, page_size)

    def list_movements(
        self, organization_id: uuid.UUID, page: int = 1, page_size: int = 30
    ) -> PaginatedResponse[InventoryMovementOut]:
        total = int(
            self.db.execute(
                select(func.count(InventoryMovement.id)).where(
                    InventoryMovement.organization_id == organization_id
                )
            ).scalar_one()
        )
        stmt = (
            select(InventoryMovement, Warehouse.name, Product.sku, Product.name)
            .join(Warehouse, Warehouse.id == InventoryMovement.warehouse_id)
            .join(Product, Product.id == InventoryMovement.product_id)
            .where(InventoryMovement.organization_id == organization_id)
            .order_by(InventoryMovement.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            InventoryMovementOut(
                id=m.id,
                warehouse_id=m.warehouse_id,
                product_id=m.product_id,
                warehouse_name=wh_name,
                sku=sku,
                product_name=prod_name,
                movement_type=m.movement_type,
                quantity=m.quantity,
                reference_type=m.reference_type,
                reference_id=m.reference_id,
                idempotency_key=m.idempotency_key,
                created_at=m.created_at,
            )
            for m, wh_name, sku, prod_name in self.db.execute(stmt).all()
        ]
        return PaginatedResponse.create(items, total, page, page_size)

    def receive_stock(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: InventoryReceiveRequest
    ) -> InventoryMovementOut:
        existing = self._check_idempotency(organization_id, payload.idempotency_key)
        if existing is not None:
            return InventoryMovementOut.model_validate(existing)

        self._validate_warehouse_and_product(
            organization_id, payload.warehouse_id, payload.product_id
        )
        inv = self._get_or_create_inventory_locked(
            organization_id, payload.warehouse_id, payload.product_id
        )
        inv.quantity_on_hand += payload.quantity
        inv.updated_at = datetime.now(UTC)

        movement = InventoryMovement(
            organization_id=organization_id,
            warehouse_id=payload.warehouse_id,
            product_id=payload.product_id,
            movement_type=MovementType.RECEIPT,
            quantity=payload.quantity,
            reference_type=payload.reference_type,
            idempotency_key=payload.idempotency_key,
            performed_by=actor_id,
        )
        self.db.add(movement)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="inventory.received",
            entity_type="inventory",
            entity_id=inv.id,
            metadata={"quantity": payload.quantity},
        )
        self.db.commit()
        self.db.refresh(movement)
        return InventoryMovementOut.model_validate(movement)

    def transfer_stock(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: InventoryTransferRequest
    ) -> list[InventoryMovementOut]:
        if payload.source_warehouse_id == payload.destination_warehouse_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Source and destination warehouses must be different.",
            )
        self._validate_warehouse_and_product(
            organization_id, payload.source_warehouse_id, payload.product_id
        )
        self._validate_warehouse_and_product(
            organization_id, payload.destination_warehouse_id, payload.product_id
        )

        source_inv = self._get_or_create_inventory_locked(
            organization_id, payload.source_warehouse_id, payload.product_id
        )
        if source_inv.quantity_on_hand - source_inv.quantity_reserved < payload.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Insufficient available stock in source warehouse for transfer.",
            )
        dest_inv = self._get_or_create_inventory_locked(
            organization_id, payload.destination_warehouse_id, payload.product_id
        )

        source_inv.quantity_on_hand -= payload.quantity
        dest_inv.quantity_on_hand += payload.quantity
        now = datetime.now(UTC)
        source_inv.updated_at = now
        dest_inv.updated_at = now

        out_key = f"{payload.idempotency_key}:out" if payload.idempotency_key else None
        in_key = f"{payload.idempotency_key}:in" if payload.idempotency_key else None

        m_out = InventoryMovement(
            organization_id=organization_id,
            warehouse_id=payload.source_warehouse_id,
            product_id=payload.product_id,
            movement_type=MovementType.TRANSFER_OUT,
            quantity=-payload.quantity,
            reference_type="warehouse_transfer",
            idempotency_key=out_key,
            performed_by=actor_id,
        )
        m_in = InventoryMovement(
            organization_id=organization_id,
            warehouse_id=payload.destination_warehouse_id,
            product_id=payload.product_id,
            movement_type=MovementType.TRANSFER_IN,
            quantity=payload.quantity,
            reference_type="warehouse_transfer",
            idempotency_key=in_key,
            performed_by=actor_id,
        )
        self.db.add_all([m_out, m_in])
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="inventory.transferred",
            entity_type="product",
            entity_id=payload.product_id,
            metadata={"quantity": payload.quantity},
        )
        self.db.commit()
        self.db.refresh(m_out)
        self.db.refresh(m_in)
        return [
            InventoryMovementOut.model_validate(m_out),
            InventoryMovementOut.model_validate(m_in),
        ]

    def adjust_stock(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: InventoryAdjustRequest
    ) -> InventoryMovementOut:
        if payload.quantity_delta == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="quantity_delta cannot be zero."
            )
        existing = self._check_idempotency(organization_id, payload.idempotency_key)
        if existing is not None:
            return InventoryMovementOut.model_validate(existing)

        self._validate_warehouse_and_product(
            organization_id, payload.warehouse_id, payload.product_id
        )
        inv = self._get_or_create_inventory_locked(
            organization_id, payload.warehouse_id, payload.product_id
        )
        new_on_hand = inv.quantity_on_hand + payload.quantity_delta
        if new_on_hand < 0 or new_on_hand < inv.quantity_reserved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Adjustment would create negative available or on-hand inventory.",
            )
        inv.quantity_on_hand = new_on_hand
        inv.updated_at = datetime.now(UTC)

        m_type = MovementType.DAMAGE if payload.reason == "damage" else MovementType.ADJUSTMENT
        movement = InventoryMovement(
            organization_id=organization_id,
            warehouse_id=payload.warehouse_id,
            product_id=payload.product_id,
            movement_type=m_type,
            quantity=payload.quantity_delta,
            reference_type=payload.reason,
            idempotency_key=payload.idempotency_key,
            performed_by=actor_id,
        )
        self.db.add(movement)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="inventory.adjusted",
            entity_type="inventory",
            entity_id=inv.id,
            metadata={"delta": payload.quantity_delta, "reason": payload.reason},
        )
        self.db.commit()
        self.db.refresh(movement)
        return InventoryMovementOut.model_validate(movement)

    def get_reorder_recommendations(
        self, organization_id: uuid.UUID
    ) -> list[ReorderRecommendationOut]:
        stmt = (
            select(Inventory, Warehouse, Product)
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .join(Product, Product.id == Inventory.product_id)
            .where(Inventory.organization_id == organization_id, Product.is_active.is_(True))
        )
        rows = self.db.execute(stmt).all()
        incoming_map = self._get_incoming_po_map(organization_id)
        demand_map = self._get_demand_stats_map(organization_id)

        sp_rows = self.db.execute(
            select(SupplierProduct, Supplier)
            .join(Supplier, Supplier.id == SupplierProduct.supplier_id)
            .where(SupplierProduct.organization_id == organization_id, Supplier.status == "active")
            .order_by(SupplierProduct.procurement_price.asc())
        ).all()
        preferred_supplier: dict[uuid.UUID, tuple[SupplierProduct, Supplier]] = {}
        for sp, sup in sp_rows:
            if sp.product_id not in preferred_supplier:
                preferred_supplier[sp.product_id] = (sp, sup)

        recs: list[ReorderRecommendationOut] = []
        for inv, wh, prod in rows:
            incoming = incoming_map.get((wh.id, prod.id), 0)
            avg_daily, std_daily = demand_map.get(prod.id, (0.0, 0.0))
            sp_pair = preferred_supplier.get(prod.id)
            lead_time = sp_pair[0].lead_time_days if sp_pair else 7
            moq = sp_pair[0].minimum_order_quantity if sp_pair else 1
            metrics = compute_inventory_metrics(
                quantity_on_hand=inv.quantity_on_hand,
                quantity_reserved=inv.quantity_reserved,
                incoming_quantity=incoming,
                avg_daily_demand=avg_daily,
                daily_demand_std=std_daily,
                lead_time_days=lead_time,
                fallback_reorder_level=prod.reorder_level,
                unit_cost=float(prod.unit_cost),
                minimum_order_quantity=moq,
            )
            if metrics.suggested_order_quantity <= 0:
                continue
            stockout_date = None
            if avg_daily > 0:
                days_left = math.floor(max(0, metrics.available_stock) / avg_daily)
                stockout_date = date.today() + timedelta(days=days_left)
            recs.append(
                ReorderRecommendationOut(
                    warehouse_id=wh.id,
                    warehouse_name=wh.name,
                    product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.name,
                    available_stock=metrics.available_stock,
                    incoming_quantity=incoming,
                    inventory_position=metrics.inventory_position,
                    reorder_point=metrics.reorder_point,
                    safety_stock=metrics.safety_stock,
                    eoq=metrics.eoq,
                    suggested_purchase_quantity=metrics.suggested_order_quantity,
                    projected_stockout_date=stockout_date,
                    preferred_supplier_id=sp_pair[1].id if sp_pair else None,
                    preferred_supplier_name=sp_pair[1].name if sp_pair else None,
                    assumptions=metrics.assumptions,
                )
            )
        return recs
