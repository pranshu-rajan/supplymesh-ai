import uuid
from datetime import date

from pydantic import BaseModel


class DashboardSummaryOut(BaseModel):
    total_orders: int
    total_revenue: float
    gross_profit: float
    active_shipments: int
    on_time_delivery_rate: float | None
    delayed_delivery_rate: float | None
    at_risk_shipments: int
    total_inventory_value: float
    products_below_reorder_level: int
    projected_stockouts: int
    avg_supplier_lead_time: float | None
    avg_shipping_cost: float | None
    inventory_turnover: float | None
    kpi_formulas: dict[str, str]
    data_notes: list[str]


class RevenueTrendPoint(BaseModel):
    period: str
    revenue: float
    orders_count: int


class DemandComparisonPoint(BaseModel):
    period: str
    observed_demand: float
    forecast_demand: float | None


class DashboardTrendsOut(BaseModel):
    revenue_series: list[RevenueTrendPoint]
    demand_series: list[DemandComparisonPoint]


class DeliveryStatusSlice(BaseModel):
    status: str
    count: int


class WarehouseComparisonPoint(BaseModel):
    warehouse_id: uuid.UUID
    warehouse_name: str
    units_on_hand: int
    units_reserved: int
    inventory_value: float


class SupplierRankingPoint(BaseModel):
    supplier_id: uuid.UUID
    supplier_name: str
    region: str
    reliability_score: float | None
    expected_lead_time_days: int


class DeliveryPerformanceOut(BaseModel):
    delivery_status_breakdown: list[DeliveryStatusSlice]
    warehouse_comparison: list[WarehouseComparisonPoint]
    supplier_rankings: list[SupplierRankingPoint]


class TopProductPoint(BaseModel):
    product_id: uuid.UUID
    sku: str
    name: str
    units_sold: int
    revenue: float


class RecentOrderPoint(BaseModel):
    id: uuid.UUID
    order_number: str
    status: str
    total_amount: float
    order_date: str


class RecentAlertPoint(BaseModel):
    id: uuid.UUID
    title: str
    severity: str
    status: str
    created_at: str


class InventoryRiskOut(BaseModel):
    risk_distribution: list[dict[str, str | int]]
    top_selling_products: list[TopProductPoint]
    recent_orders: list[RecentOrderPoint]
    recent_alerts: list[RecentAlertPoint]


class CalculatedRecommendationOut(BaseModel):
    recommendation_type: str
    priority: str
    title: str
    evidence: str
    suggested_action: str
    target_date: date | None = None
