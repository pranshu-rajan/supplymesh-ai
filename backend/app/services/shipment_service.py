import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Warehouse
from app.models.operations import Order, Shipment, ShipmentEvent
from app.schemas.common import PaginatedResponse
from app.schemas.shipments import (
    ShipmentCreate,
    ShipmentEventCreate,
    ShipmentEventOut,
    ShipmentOut,
    ShipmentStatusUpdate,
)
from app.services.audit_service import record_audit_log


class ShipmentService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_shipments(
        self,
        organization_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[ShipmentOut]:
        base = (
            select(Shipment, Order.order_number, Warehouse.name)
            .join(Order, Order.id == Shipment.order_id)
            .join(Warehouse, Warehouse.id == Shipment.warehouse_id)
            .where(Shipment.organization_id == organization_id)
        )
        count_q = select(func.count(Shipment.id)).where(
            Shipment.organization_id == organization_id
        )
        if status_filter:
            base = base.where(Shipment.status == status_filter)
            count_q = count_q.where(Shipment.status == status_filter)
        total = int(self.db.execute(count_q).scalar_one())
        rows = self.db.execute(
            base.order_by(Shipment.tracking_number.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            ShipmentOut(
                id=s.id,
                organization_id=s.organization_id,
                order_id=s.order_id,
                order_number=order_num,
                warehouse_id=s.warehouse_id,
                warehouse_name=wh_name,
                tracking_number=s.tracking_number,
                shipping_mode=s.shipping_mode,
                scheduled_dispatch_date=s.scheduled_dispatch_date,
                actual_dispatch_date=s.actual_dispatch_date,
                estimated_delivery_date=s.estimated_delivery_date,
                actual_delivery_date=s.actual_delivery_date,
                shipping_cost=s.shipping_cost,
                distance_km=s.distance_km,
                status=s.status,
                data_source=s.data_source,
            )
            for s, order_num, wh_name in rows
        ]
        return PaginatedResponse.create(items, total, page, page_size)

    def get_shipment(self, organization_id: uuid.UUID, shipment_id: uuid.UUID) -> ShipmentOut:
        row = self.db.execute(
            select(Shipment, Order.order_number, Warehouse.name)
            .join(Order, Order.id == Shipment.order_id)
            .join(Warehouse, Warehouse.id == Shipment.warehouse_id)
            .where(Shipment.organization_id == organization_id, Shipment.id == shipment_id)
        ).one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found."
            )
        s, order_num, wh_name = row
        events = list(
            self.db.execute(
                select(ShipmentEvent)
                .where(
                    ShipmentEvent.organization_id == organization_id,
                    ShipmentEvent.shipment_id == s.id,
                )
                .order_by(ShipmentEvent.event_timestamp.desc())
            )
            .scalars()
            .all()
        )
        return ShipmentOut(
            id=s.id,
            organization_id=s.organization_id,
            order_id=s.order_id,
            order_number=order_num,
            warehouse_id=s.warehouse_id,
            warehouse_name=wh_name,
            tracking_number=s.tracking_number,
            shipping_mode=s.shipping_mode,
            scheduled_dispatch_date=s.scheduled_dispatch_date,
            actual_dispatch_date=s.actual_dispatch_date,
            estimated_delivery_date=s.estimated_delivery_date,
            actual_delivery_date=s.actual_delivery_date,
            shipping_cost=s.shipping_cost,
            distance_km=s.distance_km,
            status=s.status,
            data_source=s.data_source,
            events=[ShipmentEventOut.model_validate(e) for e in events],
        )

    def create_shipment(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: ShipmentCreate
    ) -> ShipmentOut:
        order = self.db.execute(
            select(Order).where(
                Order.organization_id == organization_id, Order.id == payload.order_id
            )
        ).scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
        wh = self.db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == organization_id, Warehouse.id == payload.warehouse_id
            )
        ).scalar_one_or_none()
        if wh is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found."
            )
        tracking = payload.tracking_number.strip().upper()
        existing = self.db.execute(
            select(Shipment).where(
                Shipment.organization_id == organization_id,
                Shipment.tracking_number == tracking,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Tracking number already exists."
            )

        s = Shipment(
            organization_id=organization_id,
            order_id=order.id,
            warehouse_id=wh.id,
            tracking_number=tracking,
            shipping_mode=payload.shipping_mode,
            scheduled_dispatch_date=payload.scheduled_dispatch_date,
            estimated_delivery_date=payload.estimated_delivery_date,
            shipping_cost=payload.shipping_cost,
            distance_km=payload.distance_km,
            status="pending",
            data_source="user_entered",
        )
        self.db.add(s)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="shipment.created",
            entity_type="shipment",
            entity_id=s.id,
        )
        self.db.commit()
        return self.get_shipment(organization_id, s.id)

    def update_status(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        shipment_id: uuid.UUID,
        payload: ShipmentStatusUpdate,
    ) -> ShipmentOut:
        s = self.db.execute(
            select(Shipment).where(
                Shipment.organization_id == organization_id, Shipment.id == shipment_id
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found."
            )
        s.status = payload.status
        if payload.actual_dispatch_date is not None:
            s.actual_dispatch_date = payload.actual_dispatch_date
        if payload.actual_delivery_date is not None:
            s.actual_delivery_date = payload.actual_delivery_date
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="shipment.status_updated",
            entity_type="shipment",
            entity_id=s.id,
            metadata={"status": payload.status},
        )
        self.db.commit()
        return self.get_shipment(organization_id, s.id)

    def add_event(
        self,
        organization_id: uuid.UUID,
        shipment_id: uuid.UUID,
        payload: ShipmentEventCreate,
    ) -> ShipmentEventOut:
        s = self.db.execute(
            select(Shipment).where(
                Shipment.organization_id == organization_id, Shipment.id == shipment_id
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found."
            )
        ev = ShipmentEvent(
            organization_id=organization_id,
            shipment_id=s.id,
            event_type=payload.event_type,
            event_timestamp=datetime.now(UTC),
            latitude=payload.latitude,
            longitude=payload.longitude,
            data_source=payload.data_source,
            description=payload.description,
        )
        self.db.add(ev)
        self.db.commit()
        self.db.refresh(ev)
        return ShipmentEventOut.model_validate(ev)
