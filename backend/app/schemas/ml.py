import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class ForecastPredictRequest(BaseModel):
    product_id: uuid.UUID
    horizon_days: int = Field(default=30, ge=7, le=90)
    warehouse_id: uuid.UUID | None = None


class ForecastPointOut(BaseModel):
    forecast_date: date
    predicted_quantity: float
    lower_bound: float | None = None
    upper_bound: float | None = None


class ForecastPredictResponse(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    horizon_days: int
    model_name: str
    model_version: str
    history_basis: str
    note: str
    history: list[dict[str, float | str]]
    forecasts: list[ForecastPointOut]


class DelayPredictRequest(BaseModel):
    shipment_id: uuid.UUID | None = None
    shipping_mode: str = Field(default="Standard Class", max_length=64)
    scheduled_shipping_days: int = Field(default=4, ge=0, le=60)
    category_name: str = Field(default="Cleats", max_length=120)
    customer_segment: str = Field(default="Consumer", max_length=64)
    order_region: str = Field(default="Western Europe", max_length=120)
    market: str = Field(default="Europe", max_length=64)
    order_quantity: int = Field(default=1, ge=1, le=10000)
    order_value: float = Field(default=100.0, ge=0)


class DelayBatchPredictRequest(BaseModel):
    shipment_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class DelayPredictResponse(BaseModel):
    shipment_id: uuid.UUID | None = None
    predicted_class: int
    delay_probability: float
    risk_level: str
    top_contributing_factors: list[dict[str, Any]]
    recommended_mitigations: list[str]
    model_name: str
    model_display_name: str
    model_version: str
    predicted_at: datetime
    explanation_disclaimer: str


class ModelSummaryOut(BaseModel):
    id: str
    model_name: str
    display_name: str
    model_type: str
    version: str
    dataset_source: str
    dataset_hash: str
    training_date: str
    is_active: bool
    validation_metrics: dict[str, Any]
    test_metrics: dict[str, Any]
