import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.ml.inference.registry import get_artifact_registry
from app.models.enums import UserRole
from app.schemas.ml import (
    DelayBatchPredictRequest,
    DelayPredictRequest,
    DelayPredictResponse,
)
from app.services.ml_service import MLService

router = APIRouter(tags=["Delay Prediction"])


@router.post("/predictions/delay", response_model=DelayPredictResponse)
def predict_delay(
    payload: DelayPredictRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.LOGISTICS_MANAGER,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> DelayPredictResponse:
    return MLService(db).predict_delay(ctx.organization.id, payload)


@router.post("/predictions/delay/batch", response_model=list[DelayPredictResponse])
def predict_delay_batch(
    payload: DelayBatchPredictRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.LOGISTICS_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> list[DelayPredictResponse]:
    return MLService(db).predict_delay_batch(ctx.organization.id, payload.shipment_ids)


@router.get("/predictions/shipments/{shipment_id}")
def get_shipment_prediction_history(
    shipment_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[dict]:
    return MLService(db).get_shipment_predictions(ctx.organization.id, shipment_id)


@router.get("/predictions/model-metrics")
def get_delay_model_metrics(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    del ctx
    _, meta = get_artifact_registry().get_delay_model()
    return meta
