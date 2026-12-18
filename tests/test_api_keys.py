"""Tests for API key management, X-API-Key external ingestion, rate limits, and isolation."""

import pytest

from app.config import settings
from app.models.api_key import ApiKey
from app.services.api_keys import clear_rate_limits


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    clear_rate_limits()
    yield
    clear_rate_limits()


def _signup_and_login(client, full_name: str, email: str) -> dict:
    assert (
        client.post(
            "/api/v1/auth/signup",
            json={"full_name": full_name, "email": email, "password": "StrongPassword123!"},
        ).status_code
        == 201
    )
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def _sample_log():
    return {
        "method": "POST",
        "endpoint": "/api/v1/orders",
        "status_code": 500,
        "latency_ms": 12000.0,
        "payload_size_bytes": 256,
        "request_timestamp": "2025-01-15T03:00:00Z",
    }


def test_api_key_lifecycle_and_external_ingestion(client):
    headers_a = _signup_and_login(client, "Key Owner A", "keya@example.com")
    headers_b = _signup_and_login(client, "Key Owner B", "keyb@example.com")

    # Generate key
    r_create = client.post("/api/v1/api-keys", json={"name": "Prod Gateway"}, headers=headers_a)
    assert r_create.status_code == 201
    data = r_create.json()
    key_id = data["key"]["id"]
    plaintext_key = data["plaintext_key"]
    assert plaintext_key.startswith(data["key"]["key_prefix"])
    assert data["key"]["is_active"] is True
    assert data["key"]["last_used_at"] is None

    # List keys never exposes plaintext key or hash
    r_list = client.get("/api/v1/api-keys", headers=headers_a)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1
    assert "plaintext_key" not in r_list.json()[0]
    assert "key_hash" not in r_list.json()[0]

    # Missing or invalid X-API-Key -> 401
    assert client.post("/api/v1/ingest/logs", json=_sample_log()).status_code == 401
    assert (
        client.post(
            "/api/v1/ingest/logs",
            json=_sample_log(),
            headers={"X-API-Key": "apg_invalid_secret"},
        ).status_code
        == 401
    )

    # Valid X-API-Key ingests into User A's workspace only
    r_ingest = client.post(
        "/api/v1/ingest/logs",
        json=_sample_log(),
        headers={"X-API-Key": plaintext_key},
    )
    assert r_ingest.status_code == 201
    assert r_ingest.json()["anomaly"]["is_anomaly"] is True

    # Batch ingest via X-API-Key
    r_batch = client.post(
        "/api/v1/ingest/logs/batch",
        json={"logs": [_sample_log()]},
        headers={"X-API-Key": plaintext_key},
    )
    assert r_batch.status_code == 201
    assert r_batch.json()["accepted"] == 1

    # last_used_at updated; User A sees 2 logs, User B sees 0
    r_list_after = client.get("/api/v1/api-keys", headers=headers_a).json()
    assert r_list_after[0]["last_used_at"] is not None
    assert client.get("/api/v1/logs", headers=headers_a).json()["total"] == 2
    assert client.get("/api/v1/logs", headers=headers_b).json()["total"] == 0

    # Cross-user key management blocked (User B gets 404 on User A's key)
    assert client.get("/api/v1/api-keys", headers=headers_b).json() == []
    assert client.post(f"/api/v1/api-keys/{key_id}/revoke", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/api-keys/{key_id}/rotate", headers=headers_b).status_code == 404

    # Rotate key: old key fails (401), new key succeeds (201)
    r_rotate = client.post(f"/api/v1/api-keys/{key_id}/rotate", headers=headers_a)
    assert r_rotate.status_code == 201
    new_key = r_rotate.json()["plaintext_key"]
    new_key_id = r_rotate.json()["key"]["id"]
    assert new_key != plaintext_key

    assert (
        client.post(
            "/api/v1/ingest/logs",
            json=_sample_log(),
            headers={"X-API-Key": plaintext_key},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/ingest/logs",
            json=_sample_log(),
            headers={"X-API-Key": new_key},
        ).status_code
        == 201
    )

    # Revoke new key -> rejected (401)
    r_revoke = client.post(f"/api/v1/api-keys/{new_key_id}/revoke", headers=headers_a)
    assert r_revoke.status_code == 200
    assert r_revoke.json()["is_active"] is False
    assert r_revoke.json()["revoked_at"] is not None
    assert (
        client.post(
            "/api/v1/ingest/logs",
            json=_sample_log(),
            headers={"X-API-Key": new_key},
        ).status_code
        == 401
    )


def test_api_key_rate_limiting(client, monkeypatch):
    monkeypatch.setattr(settings, "INGEST_RATE_LIMIT_REQUESTS", 3)
    monkeypatch.setattr(settings, "INGEST_RATE_LIMIT_WINDOW_SECONDS", 60)

    headers_a = _signup_and_login(client, "Rate User", "rate@example.com")
    raw_key = client.post("/api/v1/api-keys", json={"name": "Rate Test"}, headers=headers_a).json()["plaintext_key"]

    for _ in range(3):
        r = client.post("/api/v1/ingest/logs", json=_sample_log(), headers={"X-API-Key": raw_key})
        assert r.status_code == 201

    r_limited = client.post("/api/v1/ingest/logs", json=_sample_log(), headers={"X-API-Key": raw_key})
    assert r_limited.status_code == 429
    assert "Retry-After" in r_limited.headers
