import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.ml.inference.registry import get_artifact_registry
from app.models.enums import UserRole
from app.schemas.ml import ForecastPredictRequest, ForecastPredictResponse
from app.services.ml_service import MLService

router = APIRouter(tags=["Demand Forecasting"])


@router.post("/forecasting/predict", response_model=ForecastPredictResponse)
def predict_demand(
    payload: ForecastPredictRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> ForecastPredictResponse:
    return MLService(db).predict_demand(ctx.organization.id, payload)


@router.get("/forecasting/history")
def get_forecast_history(
    limit: int = Query(default=100, ge=1, le=500),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[dict]:
    return MLService(db).list_forecast_history(ctx.organization.id, limit=limit)


@router.get("/forecasting/products/{product_id}")
def get_product_forecast(
    product_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    return MLService(db).get_product_forecast_view(ctx.organization.id, product_id)


@router.get("/forecasting/model-metrics")
def get_forecast_model_metrics(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    del ctx
    _, meta = get_artifact_registry().get_demand_model()
    return meta
