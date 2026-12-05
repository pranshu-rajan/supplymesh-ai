import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def _register_and_login(
    client: TestClient, email: str, password: str, full_name: str
) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    tokens = login.json()
    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
    }


def test_register_verify_login_refresh_and_logout_flow(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Supply",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["is_verified"] is False
    verify_token = reg_data["verification_token_preview"]
    assert verify_token

    # Verify email
    verify = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert verify.status_code == 200

    # Login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    tokens = login.json()

    # Fetch /me
    me = client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["is_verified"] is True

    # Refresh rotates token and revokes old refresh token
    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    reuse_old = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse_old.status_code == 401

    # Logout revokes active refresh token
    logout = client.post(
        "/api/v1/auth/logout", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert logout.status_code == 204
    after_logout = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert after_logout.status_code == 401


def test_forgot_and_reset_password(client: TestClient) -> None:
    _register_and_login(client, "bob@example.com", "OldPass1234!", "Bob Ops")
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "bob@example.com"})
    assert forgot.status_code == 200
    reset_token = forgot.json()["reset_token_preview"]
    assert reset_token

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass99!"},
    )
    assert reset.status_code == 200

    old_login = client.post(
        "/api/v1/auth/login", json={"email": "bob@example.com", "password": "OldPass1234!"}
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login", json={"email": "bob@example.com", "password": "NewStrongPass99!"}
    )
    assert new_login.status_code == 200


def test_organization_rbac_and_tenant_isolation(client: TestClient) -> None:
    alice = _register_and_login(client, "alice@org.com", "AlicePass123!", "Alice Admin")
    bob = _register_and_login(client, "bob@org.com", "BobPass1234!", "Bob Analyst")
    eve = _register_and_login(client, "eve@other.com", "EvePass1234!", "Eve Outsider")

    # Alice creates Org A
    org_a_resp = client.post(
        "/api/v1/organizations",
        json={"name": "Acme Logistics", "slug": "acme-logistics", "base_currency": "USD"},
        headers={"Authorization": f"Bearer {alice['access_token']}"},
    )
    assert org_a_resp.status_code == 201
    org_a_id = org_a_resp.json()["id"]

    # Alice invites Bob as data_analyst
    invite = client.post(
        "/api/v1/members",
        json={"email": "bob@org.com", "role": "data_analyst"},
        headers={
            "Authorization": f"Bearer {alice['access_token']}",
            "X-Organization-Id": org_a_id,
        },
    )
    assert invite.status_code == 201
    bob_member_id = invite.json()["id"]

    # Bob (data_analyst) can read members, but cannot invite or modify org settings
    bob_list = client.get(
        "/api/v1/members",
        headers={"Authorization": f"Bearer {bob['access_token']}", "X-Organization-Id": org_a_id},
    )
    assert bob_list.status_code == 200

    bob_invite_fail = client.post(
        "/api/v1/members",
        json={"email": "eve@other.com", "role": "administrator"},
        headers={"Authorization": f"Bearer {bob['access_token']}", "X-Organization-Id": org_a_id},
    )
    assert bob_invite_fail.status_code == 403

    bob_patch_org_fail = client.patch(
        "/api/v1/organizations/current",
        json={"name": "Hacked Org"},
        headers={"Authorization": f"Bearer {bob['access_token']}", "X-Organization-Id": org_a_id},
    )
    assert bob_patch_org_fail.status_code == 403

    # Eve (different org) cannot access Org A via X-Organization-Id
    eve_org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Other Corp", "slug": "other-corp"},
        headers={"Authorization": f"Bearer {eve['access_token']}"},
    )
    assert eve_org_b.status_code == 201
    eve_org_b_id = eve_org_b.json()["id"]

    eve_cross_access = client.get(
        "/api/v1/members",
        headers={
            "Authorization": f"Bearer {eve['access_token']}",
            "X-Organization-Id": org_a_id,
        },
    )
    assert eve_cross_access.status_code == 403

    # Eve cannot update Bob's membership in Org A even when sending Eve's own org header
    eve_idor_patch = client.patch(
        f"/api/v1/members/{bob_member_id}",
        json={"role": "administrator"},
        headers={
            "Authorization": f"Bearer {eve['access_token']}",
            "X-Organization-Id": eve_org_b_id,
        },
    )
    assert eve_idor_patch.status_code == 404


def test_demo_viewer_is_strictly_read_only(client: TestClient) -> None:
    demo = client.post("/api/v1/auth/demo")
    assert demo.status_code == 200
    demo_token = demo.json()["access_token"]
    headers = {"Authorization": f"Bearer {demo_token}"}

    me = client.get("/api/v1/me", headers=headers)
    assert me.status_code == 200
    memberships = me.json()["memberships"]
    assert len(memberships) == 1
    assert memberships[0]["role"] == "demo_viewer"
    assert memberships[0]["is_demo"] is True

    # Can read demo org members
    members = client.get("/api/v1/members", headers=headers)
    assert members.status_code == 200

    # Cannot mutate profile, create orgs, or invite members
    assert (
        client.patch("/api/v1/me", json={"full_name": "Evil"}, headers=headers).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/organizations", json={"name": "Bad", "slug": "bad-org"}, headers=headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/members",
            json={"email": "nobody@example.com", "role": "data_analyst"},
            headers=headers,
        ).status_code
        == 403
    )
