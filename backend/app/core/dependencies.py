import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import Organization, OrganizationMember, User
from app.models.enums import MembershipStatus, UserRole
from app.repositories.auth_repository import AuthRepository

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Verified user, organization, and role context for tenant-scoped requests."""

    user: User
    organization: Organization
    membership: OrganizationMember
    role: UserRole


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Verify the Bearer JWT access token and load the active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    repo = AuthRepository(db)
    user = repo.get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def get_auth_context(
    user: User = Depends(get_current_user),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve and verify active organization membership for the current user."""
    repo = AuthRepository(db)
    memberships = [
        m for m in repo.list_user_memberships(user.id) if m.status == MembershipStatus.ACTIVE
    ]
    if not memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not belong to any active organization.",
        )

    selected_membership: OrganizationMember | None = None
    if x_organization_id is not None:
        try:
            requested_org_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Organization-Id header.",
            ) from exc
        selected_membership = next(
            (m for m in memberships if m.organization_id == requested_org_id), None
        )
        if selected_membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to the requested organization.",
            )
    else:
        selected_membership = memberships[0]

    return AuthContext(
        user=user,
        organization=selected_membership.organization,
        membership=selected_membership,
        role=UserRole(selected_membership.role),
    )


def require_roles(
    *allowed_roles: UserRole, allow_demo_read: bool = False
) -> Callable[..., AuthContext]:
    """Dependency factory enforcing RBAC roles and read-only Demo Viewer protection."""

    def dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.role == UserRole.DEMO_VIEWER:
            if allow_demo_read:
                return ctx
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo Viewer has read-only access and cannot perform this action.",
            )
        if allowed_roles and ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation.",
            )
        return ctx

    return dependency
