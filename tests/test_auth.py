"""Backend authentication tests for signup, login, logout, and JWT protection."""

from datetime import timedelta

import pytest

from app.config import settings
from app.models.user import AppUser
from app.services.auth import create_access_token


@pytest.fixture(autouse=True)
def _jwt_test_secret(monkeypatch):
    """Configure a deterministic test-only JWT secret."""
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "test-only-jwt-secret-key-at-least-32-chars")


def test_signup_success_and_email_normalization(client):
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "  John Doe  ",
            "email": "  JOHN@Example.com ",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["user"]["email"] == "john@example.com"
    assert data["user"]["full_name"] == "John Doe"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]


def test_signup_duplicate_email_invalid_email_and_weak_password(client):
    payload = {
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "password": "StrongPassword123!",
    }
    assert client.post("/api/v1/auth/signup", json=payload).status_code == 201

    # Case-insensitive duplicate email -> 409
    dup = client.post(
        "/api/v1/auth/signup",
        json={**payload, "email": "JANE@example.com"},
    )
    assert dup.status_code == 409

    # Invalid email -> 422
    bad_email = client.post(
        "/api/v1/auth/signup",
        json={**payload, "email": "not-an-email"},
    )
    assert bad_email.status_code == 422

    # Weak password -> 422
    weak_pw = client.post(
        "/api/v1/auth/signup",
        json={**payload, "email": "new@example.com", "password": "weak"},
    )
    assert weak_pw.status_code == 422


def test_login_success_wrong_password_and_inactive_account(client):
    client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Alice Smith",
            "email": "alice@example.com",
            "password": "StrongPassword123!",
        },
    )

    # Wrong password -> 401
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword123!"},
    )
    assert bad_pw.status_code == 401

    # Non-existent email -> same 401 message (no email enumeration)
    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert unknown.status_code == 401
    assert bad_pw.json()["detail"] == unknown.json()["detail"]

    # Successful login -> 200 + token + HttpOnly cookie
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "ALICE@example.com", "password": "StrongPassword123!"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "alice@example.com"
    assert settings.COOKIE_NAME in ok.cookies

    # /me works via cookie
    me_cookie = client.get("/api/v1/auth/me")
    assert me_cookie.status_code == 200
    assert me_cookie.json()["email"] == "alice@example.com"

    # /me works via Bearer header
    client.cookies.clear()
    me_bearer = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_bearer.status_code == 200
    assert me_bearer.json()["email"] == "alice@example.com"

    # Logout clears cookie
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_protected_endpoint_missing_invalid_expired_and_inactive(client):
    # Missing token -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # Invalid token -> 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code
        == 401
    )

    # Create user
    signup_res = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Bob Builder",
            "email": "bob@example.com",
            "password": "StrongPassword123!",
        },
    )
    user_id = signup_res.json()["user"]["id"]

    # Expired token -> 401
    expired_token = create_access_token(
        subject=str(user_id),
        expires_delta=timedelta(seconds=-10),
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code
        == 401
    )


def test_inactive_user_rejected_on_login(client):
    # Sign up via client, then deactivate in DB via app's overridden session
    from app.database import get_session
    from app.main import app

    res = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Inactive User",
            "email": "inactive@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201

    gen = app.dependency_overrides[get_session]()
    session = next(gen)
    try:
        user = session.query(AppUser).filter(AppUser.email == "inactive@example.com").first()
        user.is_active = False
        session.commit()
    finally:
        try:
            next(gen)
        except StopIteration:
            pass

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 403
