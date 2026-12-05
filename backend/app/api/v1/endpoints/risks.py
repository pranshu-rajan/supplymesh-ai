import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import AlertStatus, UserRole
from app.schemas.common import PaginatedResponse
from app.services.risk_service import RiskCenterService

router = APIRouter(tags=["Supply Chain Risk Center"])


class AlertStatusUpdateRequest(BaseModel):
    status: AlertStatus


class AlertAssignRequest(BaseModel):
    assigned_user_id: uuid.UUID


@router.post("/risks/scan")
def scan_risks(
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
            UserRole.LOGISTICS_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return RiskCenterService(db).scan_and_generate_alerts(ctx.organization.id, ctx.user.id)


@router.get("/risks", response_model=PaginatedResponse[dict])
def list_risks(
    severity: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[dict]:
    return RiskCenterService(db).list_alerts(
        ctx.organization.id,
        severity=severity,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get("/risks/summary")
def get_risks_summary(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    return RiskCenterService(db).get_summary(ctx.organization.id)


@router.patch("/risks/{alert_id}/status")
def update_risk_status(
    alert_id: uuid.UUID,
    payload: AlertStatusUpdateRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
            UserRole.LOGISTICS_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    return RiskCenterService(db).update_status(
        ctx.organization.id, ctx.user.id, alert_id, payload.status
    )


@router.post("/risks/{alert_id}/assign")
def assign_risk_alert(
    alert_id: uuid.UUID,
    payload: AlertAssignRequest,
    ctx: AuthContext = Depends(
        require_roles(UserRole.ADMINISTRATOR, UserRole.SUPPLY_CHAIN_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> dict:
    return RiskCenterService(db).assign_user(
        ctx.organization.id, ctx.user.id, alert_id, payload.assigned_user_id
    )
