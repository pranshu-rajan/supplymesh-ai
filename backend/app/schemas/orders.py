import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import OrderStatus


class OrderItemCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0)
    discount: Decimal = Field(default=Decimal("0"), ge=0)


class OrderCreate(BaseModel):
    order_number: str = Field(min_length=1, max_length=64)
    customer_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    promised_delivery_date: date | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    reserve_stock: bool = False
    items: list[OrderItemCreate] = Field(min_length=1)


class OrderAllocateRequest(BaseModel):
    warehouse_id: uuid.UUID


class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatus


class OrderItemOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal
    discount: Decimal
    line_total: Decimal


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    customer_id: uuid.UUID | None
    warehouse_id: uuid.UUID | None
    warehouse_name: str | None = None
    order_number: str
    order_date: datetime
    promised_delivery_date: date | None
    status: str
    total_amount: Decimal
    currency: str
    is_stock_reserved: bool = False
    data_source: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut] = []
