import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models.auth import (
    Organization,
    OrganizationMember,
    RefreshToken,
    User,
    VerificationToken,
)
from app.models.enums import MembershipStatus, UserRole, VerificationTokenType
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import (
    ForgotPasswordResponse,
    LoginRequest,
    MemberInviteRequest,
    MemberOut,
    MembershipSummary,
    MemberUpdateRequest,
    OrganizationCreateRequest,
    OrganizationOut,
    OrganizationUpdateRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserMeResponse,
)

DEMO_ORG_SLUG = "demo-org"
DEMO_ORG_NAME = "SupplyMesh Demo Enterprise"
DEMO_VIEWER_EMAIL = "demo-viewer@supplymesh.ai"


class AuthService:
    """Business logic for authentication, organization onboarding, and RBAC."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AuthRepository(db)
        self.settings = get_settings()

    def _issue_tokens(self, user: User, is_demo: bool = False) -> TokenResponse:
        access_token = create_access_token(user.id, user.email, is_demo=is_demo)
        raw_refresh = generate_opaque_token()
        refresh_record = RefreshToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_refresh),
            expires_at=datetime.now(UTC) + timedelta(days=self.settings.refresh_token_expire_days),
        )
        self.db.add(refresh_record)
        self.db.commit()
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in_seconds=self.settings.access_token_expire_minutes * 60,
        )

    def register(self, payload: RegisterRequest) -> RegisterResponse:
        if payload.email.lower().strip() == DEMO_VIEWER_EMAIL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reserved demonstration email cannot be registered.",
            )
        existing = self.repo.get_user_by_email(payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = self.repo.create_user_with_profile(
            email=payload.email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            is_verified=False,
        )
        raw_verify = generate_opaque_token()
        self.db.add(
            VerificationToken(
                user_id=user.id,
                token_type=VerificationTokenType.EMAIL_VERIFY,
                token_hash=hash_opaque_token(raw_verify),
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
        )
        self.db.commit()

        preview = raw_verify if self.settings.app_env in {"development", "test"} else None
        return RegisterResponse(
            user_id=user.id,
            email=user.email,
            full_name=payload.full_name.strip(),
            is_verified=user.is_verified,
            verification_token_preview=preview,
        )

    def login(self, payload: LoginRequest) -> TokenResponse:
        user = self.repo.get_user_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled.",
            )
        is_demo = user.email == DEMO_VIEWER_EMAIL
        return self._issue_tokens(user, is_demo=is_demo)

    def refresh(self, raw_refresh_token: str) -> TokenResponse:
        token_hash = hash_opaque_token(raw_refresh_token)
        existing = self.repo.get_active_refresh_token(token_hash)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token.",
            )
        user = self.repo.get_user_by_id(existing.user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account unavailable.",
            )
        existing.revoked_at = datetime.now(UTC)
        is_demo = user.email == DEMO_VIEWER_EMAIL
        return self._issue_tokens(user, is_demo=is_demo)

    def logout(self, raw_refresh_token: str) -> None:
        token_hash = hash_opaque_token(raw_refresh_token)
        existing = self.repo.get_active_refresh_token(token_hash)
        if existing is not None:
            existing.revoked_at = datetime.now(UTC)
            self.db.commit()

    def verify_email(self, raw_token: str) -> None:
        record = self.repo.get_valid_verification_token(
            hash_opaque_token(raw_token), VerificationTokenType.EMAIL_VERIFY
        )
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired email verification token.",
            )
        user = self.repo.get_user_by_id(record.user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        user.is_verified = True
        record.used_at = datetime.now(UTC)
        self.db.commit()

    def forgot_password(self, email: str) -> ForgotPasswordResponse:
        user = self.repo.get_user_by_email(email)
        preview: str | None = None
        if user is not None and user.email != DEMO_VIEWER_EMAIL and user.is_active:
            raw_reset = generate_opaque_token()
            self.db.add(
                VerificationToken(
                    user_id=user.id,
                    token_type=VerificationTokenType.PASSWORD_RESET,
                    token_hash=hash_opaque_token(raw_reset),
                    expires_at=datetime.now(UTC) + timedelta(hours=2),
                )
            )
            self.db.commit()
            if self.settings.app_env in {"development", "test"}:
                preview = raw_reset
        return ForgotPasswordResponse(
            message="If an account matches this email, password reset instructions were generated.",
            reset_token_preview=preview,
        )

    def reset_password(self, raw_token: str, new_password: str) -> None:
        record = self.repo.get_valid_verification_token(
            hash_opaque_token(raw_token), VerificationTokenType.PASSWORD_RESET
        )
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token.",
            )
        user = self.repo.get_user_by_id(record.user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        user.password_hash = hash_password(new_password)
        record.used_at = datetime.now(UTC)
        self.db.commit()

    def login_demo_viewer(self) -> TokenResponse:
        """Issue a scoped read-only token for the isolated demo organization."""
        demo_org = self.repo.get_organization_by_slug(DEMO_ORG_SLUG)
        if demo_org is None:
            demo_org = Organization(
                name=DEMO_ORG_NAME,
                slug=DEMO_ORG_SLUG,
                base_currency="USD",
                timezone="UTC",
                is_demo=True,
                settings_json={"demo_mode": True},
            )
            self.db.add(demo_org)
            self.db.flush()

        demo_user = self.repo.get_user_by_email(DEMO_VIEWER_EMAIL)
        if demo_user is None:
            demo_user = self.repo.create_user_with_profile(
                email=DEMO_VIEWER_EMAIL,
                password_hash=hash_password(generate_opaque_token()),
                full_name="Demo Viewer (Read-Only)",
                is_verified=True,
            )

        membership = self.repo.get_membership(demo_org.id, demo_user.id)
        if membership is None:
            self.db.add(
                OrganizationMember(
                    organization_id=demo_org.id,
                    user_id=demo_user.id,
                    role=UserRole.DEMO_VIEWER,
                    status=MembershipStatus.ACTIVE,
                )
            )
        self.db.commit()
        return self._issue_tokens(demo_user, is_demo=True)

    def get_me(self, user: User) -> UserMeResponse:
        memberships = self.repo.list_user_memberships(user.id)
        summaries = [
            MembershipSummary(
                membership_id=m.id,
                organization_id=m.organization_id,
                organization_name=m.organization.name,
                organization_slug=m.organization.slug,
                is_demo=m.organization.is_demo,
                role=m.role,
                status=m.status,
            )
            for m in memberships
        ]
        return UserMeResponse(
            id=user.id,
            email=user.email,
            full_name=user.profile.full_name if user.profile else user.email,
            avatar_url=user.profile.avatar_url if user.profile else None,
            is_verified=user.is_verified,
            memberships=summaries,
        )

    def update_profile(self, user: User, payload: ProfileUpdateRequest) -> UserMeResponse:
        if user.email == DEMO_VIEWER_EMAIL:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo Viewer cannot modify profile details.",
            )
        if user.profile is not None:
            if payload.full_name is not None:
                user.profile.full_name = payload.full_name.strip()
            if payload.avatar_url is not None:
                user.profile.avatar_url = payload.avatar_url.strip() or None
            self.db.commit()
            self.db.refresh(user)
        return self.get_me(user)

    def list_organizations(self, user: User) -> list[OrganizationOut]:
        memberships = self.repo.list_user_memberships(user.id)
        return [
            OrganizationOut(
                id=m.organization.id,
                name=m.organization.name,
                slug=m.organization.slug,
                base_currency=m.organization.base_currency,
                timezone=m.organization.timezone,
                is_demo=m.organization.is_demo,
                role=m.role,
                created_at=m.organization.created_at,
            )
            for m in memberships
            if m.status == MembershipStatus.ACTIVE
        ]

    def create_organization(
        self, user: User, payload: OrganizationCreateRequest
    ) -> OrganizationOut:
        if user.email == DEMO_VIEWER_EMAIL:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo Viewer cannot create organizations.",
            )
        if self.repo.get_organization_by_slug(payload.slug) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this slug already exists.",
            )
        org = Organization(
            name=payload.name.strip(),
            slug=payload.slug.strip(),
            base_currency=payload.base_currency.upper(),
            timezone=payload.timezone.strip(),
            is_demo=False,
        )
        self.db.add(org)
        self.db.flush()
        self.db.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=user.id,
                role=UserRole.ADMINISTRATOR,
                status=MembershipStatus.ACTIVE,
            )
        )
        self.db.commit()
        self.db.refresh(org)
        return OrganizationOut(
            id=org.id,
            name=org.name,
            slug=org.slug,
            base_currency=org.base_currency,
            timezone=org.timezone,
            is_demo=org.is_demo,
            role=UserRole.ADMINISTRATOR,
            created_at=org.created_at,
        )

    def update_organization(
        self, org: Organization, payload: OrganizationUpdateRequest
    ) -> OrganizationOut:
        if org.is_demo:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo organization cannot be modified.",
            )
        if payload.name is not None:
            org.name = payload.name.strip()
        if payload.base_currency is not None:
            org.base_currency = payload.base_currency.upper()
        if payload.timezone is not None:
            org.timezone = payload.timezone.strip()
        if payload.settings_json is not None:
            org.settings_json = payload.settings_json
        self.db.commit()
        self.db.refresh(org)
        return OrganizationOut(
            id=org.id,
            name=org.name,
            slug=org.slug,
            base_currency=org.base_currency,
            timezone=org.timezone,
            is_demo=org.is_demo,
            role=UserRole.ADMINISTRATOR,
            created_at=org.created_at,
        )

    def list_members(self, organization_id: uuid.UUID) -> list[MemberOut]:
        members = self.repo.list_organization_members(organization_id)
        return [
            MemberOut(
                id=m.id,
                organization_id=m.organization_id,
                user_id=m.user_id,
                email=m.user.email,
                full_name=m.user.profile.full_name if m.user.profile else m.user.email,
                role=m.role,
                status=m.status,
                created_at=m.created_at,
            )
            for m in members
        ]

    def add_member(
        self, organization_id: uuid.UUID, payload: MemberInviteRequest
    ) -> MemberOut:
        if payload.role == UserRole.DEMO_VIEWER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot assign demo_viewer role to a standard organization.",
            )
        target_user = self.repo.get_user_by_email(payload.email)
        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user must register an account before being added.",
            )
        if target_user.email == DEMO_VIEWER_EMAIL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Demo Viewer cannot be added to customer organizations.",
            )
        if self.repo.get_membership(organization_id, target_user.id) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this organization.",
            )
        member = OrganizationMember(
            organization_id=organization_id,
            user_id=target_user.id,
            role=payload.role,
            status=MembershipStatus.ACTIVE,
        )
        self.db.add(member)
        self.db.commit()
        self.db.refresh(member)
        return MemberOut(
            id=member.id,
            organization_id=member.organization_id,
            user_id=member.user_id,
            email=target_user.email,
            full_name=target_user.profile.full_name if target_user.profile else target_user.email,
            role=member.role,
            status=member.status,
            created_at=member.created_at,
        )

    def update_member(
        self,
        organization_id: uuid.UUID,
        membership_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: MemberUpdateRequest,
    ) -> MemberOut:
        member = self.repo.get_membership_by_id(organization_id, membership_id)
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found.",
            )
        if (
            member.user_id == actor_user_id
            and payload.role is not None
            and payload.role != UserRole.ADMINISTRATOR
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot demote themselves.",
            )
        if payload.role is not None:
            if payload.role == UserRole.DEMO_VIEWER:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot assign demo_viewer role.",
                )
            member.role = payload.role
        if payload.status is not None:
            member.status = payload.status
        self.db.commit()
        self.db.refresh(member)
        return MemberOut(
            id=member.id,
            organization_id=member.organization_id,
            user_id=member.user_id,
            email=member.user.email,
            full_name=member.user.profile.full_name if member.user.profile else member.user.email,
            role=member.role,
            status=member.status,
            created_at=member.created_at,
        )
