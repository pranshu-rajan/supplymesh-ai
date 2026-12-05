import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.auth import (
    Organization,
    OrganizationMember,
    Profile,
    RefreshToken,
    User,
    VerificationToken,
)


class AuthRepository:
    """Data-access layer for users, tokens, organizations, and memberships."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_by_email(self, email: str) -> User | None:
        stmt = (
            select(User)
            .options(joinedload(User.profile), joinedload(User.memberships))
            .where(User.email == email.lower().strip())
        )
        return self.db.execute(stmt).unique().scalar_one_or_none()

    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = (
            select(User)
            .options(
                joinedload(User.profile),
                joinedload(User.memberships).joinedload(OrganizationMember.organization),
            )
            .where(User.id == user_id)
        )
        return self.db.execute(stmt).unique().scalar_one_or_none()

    def get_organization_by_slug(self, slug: str) -> Organization | None:
        stmt = select(Organization).where(Organization.slug == slug)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_organization_by_id(self, organization_id: uuid.UUID) -> Organization | None:
        stmt = select(Organization).where(Organization.id == organization_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_membership(
        self, organization_id: uuid.UUID, user_id: uuid.UUID
    ) -> OrganizationMember | None:
        stmt = (
            select(OrganizationMember)
            .options(joinedload(OrganizationMember.organization))
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_membership_by_id(
        self, organization_id: uuid.UUID, membership_id: uuid.UUID
    ) -> OrganizationMember | None:
        stmt = (
            select(OrganizationMember)
            .options(joinedload(OrganizationMember.user).joinedload(User.profile))
            .where(
                OrganizationMember.id == membership_id,
                OrganizationMember.organization_id == organization_id,
            )
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_user_memberships(self, user_id: uuid.UUID) -> list[OrganizationMember]:
        stmt = (
            select(OrganizationMember)
            .options(joinedload(OrganizationMember.organization))
            .where(OrganizationMember.user_id == user_id)
            .order_by(OrganizationMember.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_organization_members(self, organization_id: uuid.UUID) -> list[OrganizationMember]:
        stmt = (
            select(OrganizationMember)
            .options(joinedload(OrganizationMember.user).joinedload(User.profile))
            .where(OrganizationMember.organization_id == organization_id)
            .order_by(OrganizationMember.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_active_refresh_token(self, token_hash: str) -> RefreshToken | None:
        now = datetime.now(UTC)
        stmt = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_valid_verification_token(
        self, token_hash: str, token_type: str
    ) -> VerificationToken | None:
        now = datetime.now(UTC)
        stmt = select(VerificationToken).where(
            VerificationToken.token_hash == token_hash,
            VerificationToken.token_type == token_type,
            VerificationToken.used_at.is_(None),
            VerificationToken.expires_at > now,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def create_user_with_profile(
        self, email: str, password_hash: str, full_name: str, is_verified: bool = False
    ) -> User:
        user = User(
            email=email.lower().strip(), password_hash=password_hash, is_verified=is_verified
        )
        self.db.add(user)
        self.db.flush()
        profile = Profile(id=user.id, full_name=full_name)
        self.db.add(profile)
        self.db.flush()
        return user
