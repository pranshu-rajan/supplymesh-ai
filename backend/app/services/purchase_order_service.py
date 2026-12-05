import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, Warehouse
from app.models.enums import MovementType
from app.models.operations import (
    Inventory,
    InventoryMovement,
    PurchaseOrder,
    PurchaseOrderItem,
)
from app.schemas.common import PaginatedResponse
from app.schemas.purchase_orders import (
    PurchaseOrderCreate,
    PurchaseOrderItemOut,
    PurchaseOrderOut,
    PurchaseOrderReceiveRequest,
)
from app.services.audit_service import record_audit_log


class PurchaseOrderService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _build_po_out(
        self,
        po: PurchaseOrder,
        supplier_name: str,
        warehouse_name: str,
        items: list[PurchaseOrderItemOut],
    ) -> PurchaseOrderOut:
        return PurchaseOrderOut(
            id=po.id,
            organization_id=po.organization_id,
            supplier_id=po.supplier_id,
            supplier_name=supplier_name,
            warehouse_id=po.warehouse_id,
            warehouse_name=warehouse_name,
            purchase_order_number=po.purchase_order_number,
            order_date=po.order_date,
            expected_arrival_date=po.expected_arrival_date,
            status=po.status,
            total_cost=po.total_cost,
            currency=po.currency,
            items=items,
        )

    def list_purchase_orders(
        self, organization_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> PaginatedResponse[PurchaseOrderOut]:
        total = int(
            self.db.execute(
                select(func.count(PurchaseOrder.id)).where(
                    PurchaseOrder.organization_id == organization_id
                )
            ).scalar_one()
        )
        rows = self.db.execute(
            select(PurchaseOrder, Supplier.name, Warehouse.name)
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .join(Warehouse, Warehouse.id == PurchaseOrder.warehouse_id)
            .where(PurchaseOrder.organization_id == organization_id)
            .order_by(PurchaseOrder.order_date.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [self._build_po_out(po, s_name, w_name, []) for po, s_name, w_name in rows]
        return PaginatedResponse.create(items, total, page, page_size)

    def get_purchase_order(
        self, organization_id: uuid.UUID, po_id: uuid.UUID
    ) -> PurchaseOrderOut:
        row = self.db.execute(
            select(PurchaseOrder, Supplier.name, Warehouse.name)
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .join(Warehouse, Warehouse.id == PurchaseOrder.warehouse_id)
            .where(
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.id == po_id,
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found."
            )
        po, s_name, w_name = row
        item_rows = self.db.execute(
            select(PurchaseOrderItem, Product.sku, Product.name)
            .join(Product, Product.id == PurchaseOrderItem.product_id)
            .where(
                PurchaseOrderItem.organization_id == organization_id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
        ).all()
        items = [
            PurchaseOrderItemOut(
                id=item.id,
                product_id=item.product_id,
                sku=sku,
                product_name=p_name,
                ordered_quantity=item.ordered_quantity,
                received_quantity=item.received_quantity,
                unit_cost=item.unit_cost,
            )
            for item, sku, p_name in item_rows
        ]
        return self._build_po_out(po, s_name, w_name, items)

    def create_purchase_order(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: PurchaseOrderCreate
    ) -> PurchaseOrderOut:
        sup = self.db.execute(
            select(Supplier).where(
                Supplier.organization_id == organization_id, Supplier.id == payload.supplier_id
            )
        ).scalar_one_or_none()
        if sup is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

        wh = self.db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == organization_id, Warehouse.id == payload.warehouse_id
            )
        ).scalar_one_or_none()
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )

        po_num = payload.purchase_order_number.strip().upper()
        existing = self.db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.purchase_order_number == po_num,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Purchase order number already exists.",
            )

        total_cost = Decimal("0")
        po = PurchaseOrder(
            organization_id=organization_id,
            supplier_id=sup.id,
            warehouse_id=wh.id,
            purchase_order_number=po_num,
            order_date=payload.order_date or date.today(),
            expected_arrival_date=payload.expected_arrival_date,
            status="ordered",
            total_cost=Decimal("0"),
            currency=payload.currency.upper(),
            data_source="user_entered",
        )
        self.db.add(po)
        self.db.flush()

        for line in payload.items:
            prod = self.db.execute(
                select(Product).where(
                    Product.organization_id == organization_id, Product.id == line.product_id
                )
            ).scalar_one_or_none()
            if prod is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Product not found."
                )
            line_cost = Decimal(line.ordered_quantity) * line.unit_cost
            total_cost += line_cost
            self.db.add(
                PurchaseOrderItem(
                    organization_id=organization_id,
                    purchase_order_id=po.id,
                    product_id=prod.id,
                    ordered_quantity=line.ordered_quantity,
                    received_quantity=0,
                    unit_cost=line.unit_cost,
                )
            )
        po.total_cost = total_cost
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="purchase_order.created",
            entity_type="purchase_order",
            entity_id=po.id,
        )
        self.db.commit()
        return self.get_purchase_order(organization_id, po.id)

    def receive_purchase_order(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        po_id: uuid.UUID,
        payload: PurchaseOrderReceiveRequest,
    ) -> PurchaseOrderOut:
        po = self.db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.organization_id == organization_id, PurchaseOrder.id == po_id
            )
        ).scalar_one_or_none()
        if po is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found."
            )
        if po.status == "cancelled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot receive items on a cancelled purchase order.",
            )

        po_items = {
            item.id: item
            for item in self.db.execute(
                select(PurchaseOrderItem).where(
                    PurchaseOrderItem.organization_id == organization_id,
                    PurchaseOrderItem.purchase_order_id == po.id,
                )
            )
            .scalars()
            .all()
        }

        for line in payload.items:
            po_item = po_items.get(line.purchase_order_item_id)
            if po_item is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Purchase order line item not found.",
                )
            if po_item.received_quantity + line.received_quantity > po_item.ordered_quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Received quantity cannot exceed ordered quantity.",
                )
            po_item.received_quantity += line.received_quantity

            inv_stmt = select(Inventory).where(
                Inventory.organization_id == organization_id,
                Inventory.warehouse_id == po.warehouse_id,
                Inventory.product_id == po_item.product_id,
            )
            if self.db.bind and self.db.bind.dialect.name == "postgresql":
                inv_stmt = inv_stmt.with_for_update()
            inv = self.db.execute(inv_stmt).scalar_one_or_none()
            if inv is None:
                inv = Inventory(
                    organization_id=organization_id,
                    warehouse_id=po.warehouse_id,
                    product_id=po_item.product_id,
                    quantity_on_hand=0,
                    quantity_reserved=0,
                )
                self.db.add(inv)
                self.db.flush()
            inv.quantity_on_hand += line.received_quantity
            inv.updated_at = datetime.now(UTC)

            self.db.add(
                InventoryMovement(
                    organization_id=organization_id,
                    warehouse_id=po.warehouse_id,
                    product_id=po_item.product_id,
                    movement_type=MovementType.RECEIPT,
                    quantity=line.received_quantity,
                    reference_type="purchase_order",
                    reference_id=po.id,
                    performed_by=actor_id,
                )
            )

        all_received = all(
            item.received_quantity >= item.ordered_quantity for item in po_items.values()
        )
        po.status = "received" if all_received else "partially_received"
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="purchase_order.received",
            entity_type="purchase_order",
            entity_id=po.id,
            metadata={"status": po.status},
        )
        self.db.commit()
        return self.get_purchase_order(organization_id, po.id)
