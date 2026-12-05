import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ShipmentCreate(BaseModel):
    order_id: uuid.UUID
    warehouse_id: uuid.UUID
    tracking_number: str = Field(min_length=1, max_length=64)
    shipping_mode: str = Field(default="Standard Class", max_length=64)
    scheduled_dispatch_date: datetime | None = None
    estimated_delivery_date: date | None = None
    shipping_cost: Decimal = Field(default=Decimal("0"), ge=0)
    distance_km: Decimal | None = Field(default=None, ge=0)


class ShipmentStatusUpdate(BaseModel):
    status: str = Field(
        pattern=r"^(pending|dispatched|in_transit|out_for_delivery|delivered|delayed|cancelled)$"
    )
    actual_dispatch_date: datetime | None = None
    actual_delivery_date: date | None = None


class ShipmentEventCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=64)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    data_source: str = Field(default="user_entered", pattern=r"^(user_entered|simulated)$")
    description: str | None = None


class ShipmentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shipment_id: uuid.UUID
    event_type: str
    event_timestamp: datetime
    latitude: Decimal | None
    longitude: Decimal | None
    data_source: str
    description: str | None


class ShipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    order_id: uuid.UUID
    order_number: str | None = None
    warehouse_id: uuid.UUID
    warehouse_name: str | None = None
    tracking_number: str
    shipping_mode: str
    scheduled_dispatch_date: datetime | None
    actual_dispatch_date: datetime | None
    estimated_delivery_date: date | None
    actual_delivery_date: date | None
    shipping_cost: Decimal
    distance_km: Decimal | None
    status: str
    data_source: str
    events: list[ShipmentEventOut] = []
