import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import UserRole
from app.schemas.auth import (
    MemberInviteRequest,
    MemberOut,
    MemberUpdateRequest,
    OrganizationCreateRequest,
    OrganizationOut,
    OrganizationUpdateRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(tags=["Organizations & Members"])


@router.get("/organizations", response_model=list[OrganizationOut])
def list_organizations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[OrganizationOut]:
    return AuthService(db).list_organizations(user)


@router.post(
    "/organizations", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED
)
def create_organization(
    payload: OrganizationCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    return AuthService(db).create_organization(user, payload)


@router.patch("/organizations/current", response_model=OrganizationOut)
def update_current_organization(
    payload: OrganizationUpdateRequest,
    ctx: AuthContext = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    return AuthService(db).update_organization(ctx.organization, payload)


@router.get("/members", response_model=list[MemberOut])
def list_members(
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.WAREHOUSE_MANAGER,
            UserRole.LOGISTICS_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> list[MemberOut]:
    return AuthService(db).list_members(ctx.organization.id)


@router.post("/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def invite_member(
    payload: MemberInviteRequest,
    ctx: AuthContext = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> MemberOut:
    return AuthService(db).add_member(ctx.organization.id, payload)


@router.patch("/members/{member_id}", response_model=MemberOut)
def update_member(
    member_id: uuid.UUID,
    payload: MemberUpdateRequest,
    ctx: AuthContext = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> MemberOut:
    return AuthService(db).update_member(ctx.organization.id, member_id, ctx.user.id, payload)
