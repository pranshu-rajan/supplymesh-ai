import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SupplierCreate(BaseModel):
    supplier_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    region: str = Field(min_length=1, max_length=120)
    expected_lead_time_days: int = Field(default=7, gt=0, le=365)
    status: str = Field(default="active", pattern=r"^(active|on_hold|inactive)$")


class SupplierUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    region: str | None = Field(default=None, min_length=1, max_length=120)
    expected_lead_time_days: int | None = Field(default=None, gt=0, le=365)
    status: str | None = Field(default=None, pattern=r"^(active|on_hold|inactive)$")


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    supplier_code: str
    name: str
    region: str
    expected_lead_time_days: int
    status: str
    data_source: str
    latest_reliability_score: float | None = None
    has_sufficient_history: bool = False
    created_at: datetime
    updated_at: datetime


class SupplierProductCreate(BaseModel):
    product_id: uuid.UUID
    procurement_price: Decimal = Field(ge=0)
    minimum_order_quantity: int = Field(default=1, gt=0)
    lead_time_days: int = Field(default=7, gt=0, le=365)


class SupplierProductOut(BaseModel):
    id: uuid.UUID
    supplier_id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    product_name: str
    procurement_price: Decimal
    minimum_order_quantity: int
    lead_time_days: int


class SupplierPerformanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supplier_id: uuid.UUID
    period_start: date
    period_end: date
    on_time_delivery_rate: Decimal
    defect_rate: Decimal
    fulfillment_rate: Decimal
    lead_time_variance: Decimal
    reliability_score: Decimal
    data_source: str


class SupplierWeightsUpdate(BaseModel):
    on_time_delivery: int = Field(ge=0, le=100)
    product_quality: int = Field(ge=0, le=100)
    lead_time_consistency: int = Field(ge=0, le=100)
    cost_competitiveness: int = Field(ge=0, le=100)
    fulfillment: int = Field(ge=0, le=100)


class SupplierRiskScoreOut(BaseModel):
    supplier_id: uuid.UUID
    supplier_name: str
    reliability_score: float | None
    risk_tier: str
    has_sufficient_history: bool
    confidence_note: str
    weights_used: dict[str, int]
    breakdown: dict[str, float] | None
    alternative_suppliers: list[dict[str, str | float | int]]
