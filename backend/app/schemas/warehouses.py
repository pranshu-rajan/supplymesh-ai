import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class WarehouseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    warehouse_code: str = Field(min_length=1, max_length=64)
    city: str = Field(min_length=1, max_length=120)
    country: str = Field(min_length=1, max_length=120)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    storage_capacity_m3: Decimal = Field(gt=0)
    operating_status: str = Field(default="active", pattern=r"^(active|maintenance|inactive)$")


class WarehouseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    country: str | None = Field(default=None, min_length=1, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    storage_capacity_m3: Decimal | None = Field(default=None, gt=0)
    operating_status: str | None = Field(default=None, pattern=r"^(active|maintenance|inactive)$")


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    warehouse_code: str
    city: str
    country: str
    latitude: float
    longitude: float
    storage_capacity_m3: Decimal
    operating_status: str
    used_volume_m3: Decimal = Decimal("0")
    utilization_pct: float = 0.0
    total_units_on_hand: int = 0
    low_stock_count: int = 0
    data_source: str
    created_at: datetime


class NearestWarehouseOut(BaseModel):
    warehouse_id: uuid.UUID
    name: str
    warehouse_code: str
    city: str
    country: str
    latitude: float
    longitude: float
    distance_km: float
    distance_method: str
    operating_status: str


class WarehouseStockItemOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    quantity_on_hand: int
    quantity_reserved: int
    available_stock: int
    reorder_level: int
    is_low_stock: bool
