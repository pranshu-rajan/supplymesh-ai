import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.schemas.dashboard import (
    CalculatedRecommendationOut,
    DashboardSummaryOut,
    DashboardTrendsOut,
    DeliveryPerformanceOut,
    InventoryRiskOut,
)
from app.services.dashboard_service import DashboardService

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    warehouse_id: uuid.UUID | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    region: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    return DashboardService(db).get_summary(
        ctx.organization.id,
        start_date=start_date,
        end_date=end_date,
        warehouse_id=warehouse_id,
        category_id=category_id,
        supplier_id=supplier_id,
        region=region,
    )


@router.get("/dashboard/trends", response_model=DashboardTrendsOut)
def get_dashboard_trends(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    warehouse_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> DashboardTrendsOut:
    return DashboardService(db).get_trends(
        ctx.organization.id, start_date=start_date, end_date=end_date, warehouse_id=warehouse_id
    )


@router.get("/dashboard/delivery-performance", response_model=DeliveryPerformanceOut)
def get_delivery_performance(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> DeliveryPerformanceOut:
    return DashboardService(db).get_delivery_performance(ctx.organization.id)


@router.get("/dashboard/inventory-risk", response_model=InventoryRiskOut)
def get_inventory_risk(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> InventoryRiskOut:
    return DashboardService(db).get_inventory_risk(ctx.organization.id)


@router.get("/dashboard/recommendations", response_model=list[CalculatedRecommendationOut])
def get_dashboard_recommendations(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[CalculatedRecommendationOut]:
    return DashboardService(db).get_recommendations(ctx.organization.id)
