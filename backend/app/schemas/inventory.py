import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class InventoryItemOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    warehouse_id: uuid.UUID
    warehouse_name: str
    warehouse_code: str
    product_id: uuid.UUID
    sku: str
    product_name: str
    quantity_on_hand: int
    quantity_reserved: int
    available_stock: int
    incoming_quantity: int
    inventory_position: int
    reorder_point: float
    safety_stock: float
    eoq: float | None
    is_low_stock: bool
    is_overstock: bool
    projected_stockout_date: date | None
    assumptions: dict[str, float | int | str]
    updated_at: datetime


class InventoryMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    sku: str | None = None
    product_name: str | None = None
    warehouse_name: str | None = None
    movement_type: str
    quantity: int
    reference_type: str | None
    reference_id: uuid.UUID | None
    idempotency_key: str | None
    created_at: datetime


class InventoryReceiveRequest(BaseModel):
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    idempotency_key: str | None = Field(default=None, max_length=128)
    reference_type: str | None = Field(default="manual_receipt", max_length=64)


class InventoryTransferRequest(BaseModel):
    source_warehouse_id: uuid.UUID
    destination_warehouse_id: uuid.UUID
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    idempotency_key: str | None = Field(default=None, max_length=128)


class InventoryAdjustRequest(BaseModel):
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    quantity_delta: int
    reason: str = Field(default="cycle_count", max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=128)


class ReorderRecommendationOut(BaseModel):
    warehouse_id: uuid.UUID
    warehouse_name: str
    product_id: uuid.UUID
    sku: str
    product_name: str
    available_stock: int
    incoming_quantity: int
    inventory_position: int
    reorder_point: float
    safety_stock: float
    eoq: float | None
    suggested_purchase_quantity: int
    projected_stockout_date: date | None
    preferred_supplier_id: uuid.UUID | None
    preferred_supplier_name: str | None
    requires_manager_approval: bool = True
    assumptions: dict[str, float | int | str]
