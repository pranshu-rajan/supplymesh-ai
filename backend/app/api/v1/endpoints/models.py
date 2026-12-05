from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.schemas.ml import ModelSummaryOut
from app.services.ml_service import MLService

router = APIRouter(tags=["ML Models"])


@router.get("/models", response_model=list[ModelSummaryOut])
def list_models(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[ModelSummaryOut]:
    del ctx
    return MLService(db).list_models()


@router.get("/models/{model_id}/metrics")
def get_model_metrics(
    model_id: str,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    del ctx
    return MLService(db).get_model_metadata_by_id(model_id)


@router.get("/models/{model_id}/feature-importance")
def get_model_feature_importance(
    model_id: str,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[dict]:
    del ctx
    meta = MLService(db).get_model_metadata_by_id(model_id)
    return list(meta.get("feature_importance", []))
