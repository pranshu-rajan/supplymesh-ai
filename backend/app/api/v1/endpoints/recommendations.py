import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.services.recommendation_service import RecommendationService

router = APIRouter(tags=["Recommendations"])


@router.post("/recommendations/generate")
def generate_recommendations(
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return RecommendationService(db).generate_recommendations(ctx.organization.id, ctx.user.id)


@router.get("/recommendations", response_model=PaginatedResponse[dict])
def list_recommendations(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[dict]:
    return RecommendationService(db).list_recommendations(
        ctx.organization.id, status_filter=status_filter, page=page, page_size=page_size
    )


@router.post("/recommendations/{rec_id}/approve")
def approve_recommendation(
    rec_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> dict:
    return RecommendationService(db).approve_recommendation(
        ctx.organization.id, ctx.user.id, rec_id
    )


@router.post("/recommendations/{rec_id}/reject")
def reject_recommendation(
    rec_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> dict:
    return RecommendationService(db).reject_recommendation(
        ctx.organization.id, ctx.user.id, rec_id
    )
