import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    category_id: uuid.UUID | None = None
    unit_price: Decimal = Field(ge=0)
    unit_cost: Decimal = Field(ge=0)
    weight_kg: Decimal = Field(default=Decimal("0"), ge=0)
    volume_m3: Decimal = Field(default=Decimal("0"), ge=0)
    reorder_level: int = Field(default=10, ge=0)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    category_id: uuid.UUID | None = None
    unit_price: Decimal | None = Field(default=None, ge=0)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    weight_kg: Decimal | None = Field(default=None, ge=0)
    volume_m3: Decimal | None = Field(default=None, ge=0)
    reorder_level: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    category_id: uuid.UUID | None
    category_name: str | None = None
    sku: str
    name: str
    description: str | None
    unit_price: Decimal
    unit_cost: Decimal
    weight_kg: Decimal
    volume_m3: Decimal
    reorder_level: int
    is_active: bool
    data_source: str
    created_at: datetime
    updated_at: datetime


class CsvImportResult(BaseModel):
    import_job_id: uuid.UUID
    status: str
    total_rows: int
    processed_rows: int
    errors: list[dict[str, str | int]]
