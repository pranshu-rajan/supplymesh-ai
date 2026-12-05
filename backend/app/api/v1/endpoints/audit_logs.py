from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import UserRole
from app.models.intelligence import AuditLog
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["Audit Logs"])


@router.get("/audit-logs", response_model=PaginatedResponse[dict])
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[dict]:
    total = int(
        db.execute(
            select(func.count(AuditLog.id)).where(
                AuditLog.organization_id == ctx.organization.id
            )
        ).scalar_one()
    )
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.organization_id == ctx.organization.id)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": str(log.id),
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": str(log.entity_id) if log.entity_id else None,
            "actor_email": email,
            "metadata": log.metadata_json,
            "created_at": log.created_at.isoformat(),
        }
        for log, email in rows
    ]
    return PaginatedResponse.create(items, total, page, page_size)
