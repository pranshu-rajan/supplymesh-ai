import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.catalog import Customer, Product, Warehouse
from app.models.enums import MovementType, OrderStatus
from app.models.operations import Inventory, InventoryMovement, Order, OrderItem
from app.schemas.common import PaginatedResponse
from app.schemas.orders import OrderCreate, OrderItemOut, OrderOut
from app.services.audit_service import record_audit_log
from app.utils.csv_utils import generate_sanitized_csv

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.PROCESSING, OrderStatus.CANCELLED},
    OrderStatus.PROCESSING: {OrderStatus.PACKED, OrderStatus.CANCELLED},
    OrderStatus.PACKED: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: {OrderStatus.RETURNED},
    OrderStatus.CANCELLED: set(),
    OrderStatus.RETURNED: set(),
}


class OrderService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _has_active_reservation(self, organization_id: uuid.UUID, order_id: uuid.UUID) -> bool:
        net_reserved = self.db.execute(
            select(func.coalesce(func.sum(InventoryMovement.quantity), 0)).where(
                InventoryMovement.organization_id == organization_id,
                InventoryMovement.reference_type == "order",
                InventoryMovement.reference_id == order_id,
                InventoryMovement.movement_type.in_(
                    [MovementType.RESERVATION, MovementType.RELEASE, MovementType.DISPATCH]
                ),
            )
        ).scalar_one()
        return int(net_reserved or 0) > 0

    def _reserve_for_order(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        order: Order,
        warehouse_id: uuid.UUID,
        items: list[OrderItem],
    ) -> None:
        if self._has_active_reservation(organization_id, order.id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Stock is already reserved for this order.",
            )
        wh = self.db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == organization_id, Warehouse.id == warehouse_id
            )
        ).scalar_one_or_none()
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        if wh.operating_status != "active":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot allocate stock from an inactive warehouse.",
            )

        for item in items:
            stmt = select(Inventory).where(
                Inventory.organization_id == organization_id,
                Inventory.warehouse_id == warehouse_id,
                Inventory.product_id == item.product_id,
            )
            if self.db.bind and self.db.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update()
            inv = self.db.execute(stmt).scalar_one_or_none()
            available = (inv.quantity_on_hand - inv.quantity_reserved) if inv else 0
            if inv is None or available < item.quantity:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Insufficient stock in warehouse {wh.warehouse_code} for product "
                        f"{item.product_id} (available={available}, needed={item.quantity})."
                    ),
                )
            inv.quantity_reserved += item.quantity
            inv.updated_at = datetime.now(UTC)
            self.db.add(
                InventoryMovement(
                    organization_id=organization_id,
                    warehouse_id=warehouse_id,
                    product_id=item.product_id,
                    movement_type=MovementType.RESERVATION,
                    quantity=item.quantity,
                    reference_type="order",
                    reference_id=order.id,
                    performed_by=actor_id,
                )
            )
        order.warehouse_id = warehouse_id

    def _release_for_order(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        order: Order,
        items: list[OrderItem],
        *,
        dispatch: bool = False,
    ) -> None:
        if not order.warehouse_id or not self._has_active_reservation(organization_id, order.id):
            if dispatch and order.warehouse_id:
                for item in items:
                    stmt = select(Inventory).where(
                        Inventory.organization_id == organization_id,
                        Inventory.warehouse_id == order.warehouse_id,
                        Inventory.product_id == item.product_id,
                    )
                    if self.db.bind and self.db.bind.dialect.name == "postgresql":
                        stmt = stmt.with_for_update()
                    inv = self.db.execute(stmt).scalar_one_or_none()
                    available = (inv.quantity_on_hand - inv.quantity_reserved) if inv else 0
                    if inv is None or available < item.quantity:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Insufficient unreserved stock to dispatch order.",
                        )
                    inv.quantity_on_hand -= item.quantity
                    inv.updated_at = datetime.now(UTC)
                    self.db.add(
                        InventoryMovement(
                            organization_id=organization_id,
                            warehouse_id=order.warehouse_id,
                            product_id=item.product_id,
                            movement_type=MovementType.DISPATCH,
                            quantity=-item.quantity,
                            reference_type="order",
                            reference_id=order.id,
                            performed_by=actor_id,
                        )
                    )
            return

        for item in items:
            stmt = select(Inventory).where(
                Inventory.organization_id == organization_id,
                Inventory.warehouse_id == order.warehouse_id,
                Inventory.product_id == item.product_id,
            )
            if self.db.bind and self.db.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update()
            inv = self.db.execute(stmt).scalar_one_or_none()
            if inv is not None:
                release_qty = min(inv.quantity_reserved, item.quantity)
                inv.quantity_reserved -= release_qty
                if dispatch:
                    if inv.quantity_on_hand < item.quantity:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Insufficient stock on hand to dispatch order.",
                        )
                    inv.quantity_on_hand -= item.quantity
                inv.updated_at = datetime.now(UTC)
                self.db.add(
                    InventoryMovement(
                        organization_id=organization_id,
                        warehouse_id=order.warehouse_id,
                        product_id=item.product_id,
                        movement_type=(
                            MovementType.DISPATCH if dispatch else MovementType.RELEASE
                        ),
                        quantity=-item.quantity,
                        reference_type="order",
                        reference_id=order.id,
                        performed_by=actor_id,
                    )
                )

    def _get_order_orm(self, organization_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = self.db.execute(
            select(Order).where(Order.organization_id == organization_id, Order.id == order_id)
        ).scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
        return order

    def _get_order_items(self, organization_id: uuid.UUID, order_id: uuid.UUID) -> list[OrderItem]:
        return list(
            self.db.execute(
                select(OrderItem).where(
                    OrderItem.organization_id == organization_id, OrderItem.order_id == order_id
                )
            )
            .scalars()
            .all()
        )

    def get_order(self, organization_id: uuid.UUID, order_id: uuid.UUID) -> OrderOut:
        order = self._get_order_orm(organization_id, order_id)
        wh_name = None
        if order.warehouse_id:
            wh = self.db.execute(
                select(Warehouse.name).where(Warehouse.id == order.warehouse_id)
            ).scalar_one_or_none()
            wh_name = wh
        item_rows = self.db.execute(
            select(OrderItem, Product.sku, Product.name)
            .join(Product, Product.id == OrderItem.product_id)
            .where(OrderItem.organization_id == organization_id, OrderItem.order_id == order.id)
        ).all()
        items = [
            OrderItemOut(
                id=i.id,
                product_id=i.product_id,
                sku=sku,
                product_name=p_name,
                quantity=i.quantity,
                unit_price=i.unit_price,
                discount=i.discount,
                line_total=i.line_total,
            )
            for i, sku, p_name in item_rows
        ]
        return OrderOut(
            id=order.id,
            organization_id=order.organization_id,
            customer_id=order.customer_id,
            warehouse_id=order.warehouse_id,
            warehouse_name=wh_name,
            order_number=order.order_number,
            order_date=order.order_date,
            promised_delivery_date=order.promised_delivery_date,
            status=order.status,
            total_amount=order.total_amount,
            currency=order.currency,
            is_stock_reserved=self._has_active_reservation(organization_id, order.id),
            data_source=order.data_source,
            created_at=order.created_at,
            updated_at=order.updated_at,
            items=items,
        )

    def list_orders(
        self,
        organization_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        search: str | None = None,
        warehouse_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[OrderOut]:
        base = (
            select(Order, Warehouse.name)
            .outerjoin(Warehouse, Warehouse.id == Order.warehouse_id)
            .where(Order.organization_id == organization_id)
        )
        count_q = select(func.count(Order.id)).where(Order.organization_id == organization_id)
        if status_filter:
            base = base.where(Order.status == status_filter)
            count_q = count_q.where(Order.status == status_filter)
        if warehouse_id is not None:
            base = base.where(Order.warehouse_id == warehouse_id)
            count_q = count_q.where(Order.warehouse_id == warehouse_id)
        if search:
            pat = f"%{search.strip()}%"
            cond = or_(Order.order_number.ilike(pat), Order.status.ilike(pat))
            base = base.where(cond)
            count_q = count_q.where(cond)

        total = int(self.db.execute(count_q).scalar_one())
        rows = self.db.execute(
            base.order_by(Order.order_date.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            OrderOut(
                id=o.id,
                organization_id=o.organization_id,
                customer_id=o.customer_id,
                warehouse_id=o.warehouse_id,
                warehouse_name=wh_name,
                order_number=o.order_number,
                order_date=o.order_date,
                promised_delivery_date=o.promised_delivery_date,
                status=o.status,
                total_amount=o.total_amount,
                currency=o.currency,
                is_stock_reserved=False,
                data_source=o.data_source,
                created_at=o.created_at,
                updated_at=o.updated_at,
                items=[],
            )
            for o, wh_name in rows
        ]
        return PaginatedResponse.create(items, total, page, page_size)

    def create_order(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: OrderCreate
    ) -> OrderOut:
        num = payload.order_number.strip().upper()
        existing = self.db.execute(
            select(Order).where(Order.organization_id == organization_id, Order.order_number == num)
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Order number already exists."
            )

        if payload.customer_id is not None:
            cust = self.db.execute(
                select(Customer).where(
                    Customer.organization_id == organization_id, Customer.id == payload.customer_id
                )
            ).scalar_one_or_none()
            if cust is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
                )

        if payload.warehouse_id is not None:
            wh = self.db.execute(
                select(Warehouse).where(
                    Warehouse.organization_id == organization_id,
                    Warehouse.id == payload.warehouse_id,
                )
            ).scalar_one_or_none()
            if wh is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
                )

        order = Order(
            organization_id=organization_id,
            customer_id=payload.customer_id,
            warehouse_id=payload.warehouse_id,
            order_number=num,
            order_date=datetime.now(UTC),
            promised_delivery_date=payload.promised_delivery_date,
            status=OrderStatus.PENDING,
            total_amount=Decimal("0"),
            currency=payload.currency.upper(),
            data_source="user_entered",
        )
        self.db.add(order)
        self.db.flush()

        created_items: list[OrderItem] = []
        total_amount = Decimal("0")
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
            unit_price = line.unit_price if line.unit_price is not None else prod.unit_price
            line_total = max(
                Decimal("0"), (Decimal(line.quantity) * unit_price) - line.discount
            )
            total_amount += line_total
            oi = OrderItem(
                organization_id=organization_id,
                order_id=order.id,
                product_id=prod.id,
                quantity=line.quantity,
                unit_price=unit_price,
                discount=line.discount,
                line_total=line_total,
            )
            self.db.add(oi)
            created_items.append(oi)

        order.total_amount = total_amount
        self.db.flush()

        if payload.reserve_stock:
            if payload.warehouse_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="warehouse_id is required when reserve_stock is true.",
                )
            self._reserve_for_order(
                organization_id, actor_id, order, payload.warehouse_id, created_items
            )
            order.status = OrderStatus.CONFIRMED

        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="order.created",
            entity_type="order",
            entity_id=order.id,
            metadata={"order_number": num, "reserved": payload.reserve_stock},
        )
        self.db.commit()
        return self.get_order(organization_id, order.id)

    def allocate_order(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        order_id: uuid.UUID,
        warehouse_id: uuid.UUID,
    ) -> OrderOut:
        order = self._get_order_orm(organization_id, order_id)
        if order.status in {OrderStatus.SHIPPED, OrderStatus.DELIVERED, OrderStatus.CANCELLED}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot allocate stock for order in status {order.status}.",
            )
        items = self._get_order_items(organization_id, order.id)
        self._reserve_for_order(organization_id, actor_id, order, warehouse_id, items)
        if order.status == OrderStatus.PENDING:
            order.status = OrderStatus.CONFIRMED
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="order.allocated",
            entity_type="order",
            entity_id=order.id,
            metadata={"warehouse_id": str(warehouse_id)},
        )
        self.db.commit()
        return self.get_order(organization_id, order.id)

    def update_status(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        order_id: uuid.UUID,
        next_status: OrderStatus,
    ) -> OrderOut:
        order = self._get_order_orm(organization_id, order_id)
        current = OrderStatus(order.status)
        if next_status not in ALLOWED_TRANSITIONS[current]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid order transition from {current} to {next_status}.",
            )
        items = self._get_order_items(organization_id, order.id)

        if next_status == OrderStatus.CANCELLED:
            self._release_for_order(organization_id, actor_id, order, items, dispatch=False)
        elif next_status == OrderStatus.SHIPPED:
            if not order.warehouse_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Order must be assigned to a warehouse before shipping.",
                )
            self._release_for_order(organization_id, actor_id, order, items, dispatch=True)
        elif next_status == OrderStatus.RETURNED and order.warehouse_id:
            for item in items:
                inv = self.db.execute(
                    select(Inventory).where(
                        Inventory.organization_id == organization_id,
                        Inventory.warehouse_id == order.warehouse_id,
                        Inventory.product_id == item.product_id,
                    )
                ).scalar_one_or_none()
                if inv is not None:
                    inv.quantity_on_hand += item.quantity
                    inv.updated_at = datetime.now(UTC)
                    self.db.add(
                        InventoryMovement(
                            organization_id=organization_id,
                            warehouse_id=order.warehouse_id,
                            product_id=item.product_id,
                            movement_type=MovementType.RETURN,
                            quantity=item.quantity,
                            reference_type="order",
                            reference_id=order.id,
                            performed_by=actor_id,
                        )
                    )

        order.status = next_status
        order.updated_at = datetime.now(UTC)
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="order.status_updated",
            entity_type="order",
            entity_id=order.id,
            metadata={"from": current, "to": next_status},
        )
        self.db.commit()
        return self.get_order(organization_id, order.id)

    def cancel_order(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, order_id: uuid.UUID
    ) -> OrderOut:
        return self.update_status(organization_id, actor_id, order_id, OrderStatus.CANCELLED)

    def export_csv(self, organization_id: uuid.UUID) -> str:
        page_res = self.list_orders(organization_id, page=1, page_size=5000)
        headers = [
            "order_number",
            "order_date",
            "promised_delivery_date",
            "status",
            "warehouse",
            "total_amount",
            "currency",
        ]
        rows = [
            [
                o.order_number,
                o.order_date.isoformat(),
                o.promised_delivery_date.isoformat() if o.promised_delivery_date else "",
                o.status,
                o.warehouse_name or "",
                str(o.total_amount),
                o.currency,
            ]
            for o in page_res.items
        ]
        return generate_sanitized_csv(headers, rows)
