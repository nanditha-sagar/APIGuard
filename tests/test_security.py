"""Security regression tests for headers, CSRF origin check, login rate limits, and header redaction."""

import pytest

from app.config import settings
from app.services.auth import clear_auth_rate_limits


@pytest.fixture(autouse=True)
def _reset_auth_limits():
    clear_auth_rate_limits()
    yield
    clear_auth_rate_limits()


def test_security_headers_present(client):
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.headers.get("x-content-type-options") == "nosniff"
    assert r_health.headers.get("x-frame-options") == "DENY"
    assert r_health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "permissions-policy" in r_health.headers

    r_auth = client.get("/api/v1/auth/me")
    assert r_auth.status_code == 401
    assert r_auth.headers.get("cache-control") == "no-store"


def test_csrf_origin_check_blocks_cross_origin_cookie_mutations(client):
    client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "CSRF User",
            "email": "csrf@example.com",
            "password": "StrongPassword123!",
        },
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "csrf@example.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200

    # Cross-origin cookie POST must be blocked with 403
    r_evil = client.post(
        "/api/v1/api-keys",
        json={"name": "Evil Key"},
        headers={"Origin": "https://evil.example.com"},
    )
    assert r_evil.status_code == 403
    assert "CSRF" in r_evil.json()["detail"]

    # Allowed origin succeeds
    r_ok = client.post(
        "/api/v1/api-keys",
        json={"name": "Safe Key"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert r_ok.status_code == 201


def test_login_rate_limiting(client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_REQUESTS", 3)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)

    for _ in range(3):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "rate@example.com", "password": "WrongPassword123!"},
        )
        assert r.status_code == 401

    r_limited = client.post(
        "/api/v1/auth/login",
        json={"email": "rate@example.com", "password": "WrongPassword123!"},
    )
    assert r_limited.status_code == 429
    assert "Retry-After" in r_limited.headers


def test_sensitive_request_headers_redacted_on_ingest(auth_client):
    r_post = auth_client.post(
        "/api/v1/logs",
        json={
            "method": "POST",
            "endpoint": "/api/v1/orders",
            "status_code": 200,
            "latency_ms": 120.0,
            "payload_size_bytes": 64,
            "request_timestamp": "2025-01-15T14:00:00Z",
            "request_headers": {
                "Content-Type": "application/json",
                "Authorization": "Bearer super-secret-jwt",
                "Cookie": "session=secret",
                "X-API-Key": "apg_secret_key",
            },
        },
    )
    assert r_post.status_code == 201

    logs = auth_client.get("/api/v1/logs").json()["items"]
    stored_headers = logs[0]["request_headers"]
    assert stored_headers["Content-Type"] == "application/json"
    assert stored_headers["Authorization"] == "[REDACTED]"
    assert stored_headers["Cookie"] == "[REDACTED]"
    assert stored_headers["X-API-Key"] == "[REDACTED]"
