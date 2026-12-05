import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PurchaseOrderItemCreate(BaseModel):
    product_id: uuid.UUID
    ordered_quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)


class PurchaseOrderCreate(BaseModel):
    supplier_id: uuid.UUID
    warehouse_id: uuid.UUID
    purchase_order_number: str = Field(min_length=1, max_length=64)
    order_date: date | None = None
    expected_arrival_date: date | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    items: list[PurchaseOrderItemCreate] = Field(min_length=1)


class PurchaseOrderItemOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    product_name: str
    ordered_quantity: int
    received_quantity: int
    unit_cost: Decimal


class PurchaseOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_name: str
    warehouse_id: uuid.UUID
    warehouse_name: str
    purchase_order_number: str
    order_date: date
    expected_arrival_date: date | None
    status: str
    total_cost: Decimal
    currency: str
    items: list[PurchaseOrderItemOut] = []


class PurchaseOrderReceiveLine(BaseModel):
    purchase_order_item_id: uuid.UUID
    received_quantity: int = Field(gt=0)


class PurchaseOrderReceiveRequest(BaseModel):
    items: list[PurchaseOrderReceiveLine] = Field(min_length=1)
