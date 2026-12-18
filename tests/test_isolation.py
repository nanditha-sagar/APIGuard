"""Cross-user data isolation, ML isolation, and user preferences tests."""


def _register_and_login(client, full_name: str, email: str) -> str:
    r_signup = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": full_name,
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    assert r_signup.status_code == 201

    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert r_login.status_code == 200
    client.cookies.clear()
    return r_login.json()["access_token"]


def test_unauthenticated_requests_rejected_on_data_endpoints(client):
    assert client.get("/api/v1/logs").status_code == 401
    assert client.post("/api/v1/logs", json={}).status_code == 401
    assert client.get("/api/v1/anomalies").status_code == 401
    assert client.get("/api/v1/test-cases").status_code == 401
    assert client.get("/api/v1/stats").status_code == 401
    assert client.get("/api/v1/model/status").status_code == 401
    assert client.post("/api/v1/model/train", json={}).status_code == 401
    assert client.get("/api/v1/auth/preferences").status_code == 401


def test_strict_cross_user_data_and_ml_isolation(client, seed_logs):
    token_a = _register_and_login(client, "User Alpha", "alpha@example.com")
    token_b = _register_and_login(client, "User Beta", "beta@example.com")

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A ingests seed_logs (15 logs) and trains their own model
    r_batch_a = client.post("/api/v1/logs/batch", json={"logs": seed_logs}, headers=headers_a)
    assert r_batch_a.status_code == 201
    assert r_batch_a.json()["accepted"] == len(seed_logs)

    r_train_a = client.post(
        "/api/v1/model/train",
        json={"window_size": 100, "contamination": 0.1},
        headers=headers_a,
    )
    assert r_train_a.status_code == 200

    # User A has anomalies, test cases, and stats snapshot
    anoms_a = client.get("/api/v1/anomalies", headers=headers_a).json()["items"]
    assert len(anoms_a) >= 2
    anomaly_id_a = anoms_a[0]["id"]
    stats_a_before = client.get("/api/v1/stats", headers=headers_a).json()
    logs_a_before = client.get("/api/v1/logs", headers=headers_a).json()["total"]
    tc_a_before = client.get("/api/v1/test-cases", headers=headers_a).json()["total"]
    model_a_before = client.get("/api/v1/model/status", headers=headers_a).json()

    # 1 & 2. User B sees ZERO logs, anomalies, test cases, empty charts, and 0% anomaly rate
    assert client.get("/api/v1/logs", headers=headers_b).json()["total"] == 0
    assert client.get("/api/v1/anomalies", headers=headers_b).json()["total"] == 0
    assert client.get("/api/v1/test-cases", headers=headers_b).json()["total"] == 0
    stats_b = client.get("/api/v1/stats", headers=headers_b).json()
    assert stats_b == {
        "total_logs": 0,
        "total_anomalies": 0,
        "anomaly_rate": 0.0,
        "top_flagged_endpoints": [],
        "flag_distribution": {},
        "anomalies_by_hour": {},
    }

    # 3. User B's ML model status is independent of User A's trained model
    model_b = client.get("/api/v1/model/status", headers=headers_b).json()
    assert model_b == {
        "loaded": False,
        "model_version": None,
        "trained_at": None,
        "n_estimators": None,
        "contamination": None,
        "training_status": "idle",
        "last_error": None,
        "trained_on": None,
        "eligible_logs": 0,
        "next_train_at": 500,
        "progress_percent": 0.0,
    }

    # 4. User B cannot access User A's data through any API endpoint
    assert client.get("/api/v1/logs?endpoint=/api/v1/orders", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/v1/anomalies/{anomaly_id_a}", headers=headers_b).status_code == 404
    assert (
        client.post(f"/api/v1/anomalies/{anomaly_id_a}/generate-test-case", headers=headers_b).status_code
        == 404
    )

    # User B cannot train on User A's logs (insufficient data -> 422)
    assert (
        client.post(
            "/api/v1/model/train",
            json={"window_size": 100, "contamination": 0.1},
            headers=headers_b,
        ).status_code
        == 422
    )

    # 5. User B ingests normal + anomalous logs; User A's dashboard remains unchanged
    r_b_log = client.post(
        "/api/v1/logs",
        json={
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": 90.0,
            "payload_size_bytes": 128,
            "request_timestamp": "2025-01-15T14:00:00Z",
        },
        headers=headers_b,
    )
    assert r_b_log.status_code == 201
    r_b_anom = client.post(
        "/api/v1/logs",
        json={
            "method": "POST",
            "endpoint": "/api/v1/orders",
            "status_code": 500,
            "latency_ms": 12000.0,
            "payload_size_bytes": 250000,
            "request_timestamp": "2025-01-15T03:00:00Z",
        },
        headers=headers_b,
    )
    assert r_b_anom.status_code == 201
    assert r_b_anom.json()["anomaly"]["is_anomaly"] is True

    assert client.get("/api/v1/logs", headers=headers_b).json()["total"] == 2
    assert client.get("/api/v1/stats", headers=headers_a).json() == stats_a_before
    assert client.get("/api/v1/logs", headers=headers_a).json()["total"] == logs_a_before
    assert client.get("/api/v1/test-cases", headers=headers_a).json()["total"] == tc_a_before
    assert client.get("/api/v1/model/status", headers=headers_a).json() == model_a_before


def test_user_preferences_isolation(client):
    token_a = _register_and_login(client, "Pref User A", "prefa@example.com")
    token_b = _register_and_login(client, "Pref User B", "prefb@example.com")

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Default empty preferences
    assert client.get("/api/v1/auth/preferences", headers=headers_a).json()["preferences"] == {}

    # Update User A preferences
    r_put = client.put(
        "/api/v1/auth/preferences",
        json={"preferences": {"default_page_size": 50, "theme": "dark"}},
        headers=headers_a,
    )
    assert r_put.status_code == 200
    assert r_put.json()["preferences"] == {"default_page_size": 50, "theme": "dark"}

    # User B's preferences remain isolated
    assert client.get("/api/v1/auth/preferences", headers=headers_b).json()["preferences"] == {}
