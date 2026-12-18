"""Tests for user-isolated endpoint analytics, time-range filtering, and anomaly insights."""

from datetime import datetime, timedelta, timezone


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


def test_analytics_percentiles_time_ranges_compare_and_isolation(client):
    headers_a = _signup_and_login(client, "Analytics A", "ana@example.com")
    headers_b = _signup_and_login(client, "Analytics B", "anb@example.com")

    # Unauthenticated rejected
    assert client.get("/api/v1/analytics/overview").status_code == 401
    assert client.get("/api/v1/analytics/compare?endpoints=/a").status_code == 401

    now = datetime.now(timezone.utc)
    recent_logs = [
        {
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": float(lat),
            "payload_size_bytes": 128,
            "request_timestamp": (now - timedelta(minutes=10)).isoformat(),
        }
        for lat in [100, 200, 300, 400, 500]
    ] + [
        {
            "method": "POST",
            "endpoint": "/api/v1/orders",
            "status_code": 500,
            "latency_ms": 12000.0,
            "payload_size_bytes": 256,
            "request_timestamp": (now - timedelta(minutes=5)).isoformat(),
        },
        # Older log (3 days ago): included in 7d/30d, excluded from 1h/24h
        {
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": 50.0,
            "payload_size_bytes": 128,
            "request_timestamp": (now - timedelta(days=3)).isoformat(),
        },
    ]

    assert (
        client.post("/api/v1/logs/batch", json={"logs": recent_logs}, headers=headers_a).status_code
        == 201
    )

    # 1h range excludes the 3-day-old log -> 6 requests
    r_1h = client.get("/api/v1/analytics/overview?range=1h", headers=headers_a)
    assert r_1h.status_code == 200
    d_1h = r_1h.json()
    assert d_1h["total_requests"] == 6
    assert d_1h["total_errors"] == 1
    assert d_1h["status_distribution"]["groups"]["2xx"] == 5
    assert d_1h["status_distribution"]["groups"]["5xx"] == 1
    assert len(d_1h["slowest_endpoints"]) == 2
    assert d_1h["slowest_endpoints"][0]["endpoint"] == "/api/v1/orders"
    assert d_1h["failing_endpoints"][0]["endpoint"] == "/api/v1/orders"
    assert len(d_1h["timeseries"]) >= 1

    products_metrics = next(e for e in d_1h["endpoints"] if e["endpoint"] == "/api/v1/products")
    assert products_metrics["median_latency_ms"] == 300.0
    assert products_metrics["p95_latency_ms"] >= 480.0
    assert products_metrics["p99_latency_ms"] >= 490.0

    # 7d range includes the 3-day-old log -> 7 requests
    r_7d = client.get("/api/v1/analytics/overview?range=7d", headers=headers_a)
    assert r_7d.status_code == 200
    assert r_7d.json()["total_requests"] == 7

    # Invalid range -> 422
    assert client.get("/api/v1/analytics/overview?range=99d", headers=headers_a).status_code == 422

    # Compare endpoints
    r_cmp = client.get(
        "/api/v1/analytics/compare?endpoints=/api/v1/products,/api/v1/orders&range=7d",
        headers=headers_a,
    )
    assert r_cmp.status_code == 200
    assert len(r_cmp.json()["series"]) == 2

    # Explainable anomaly insights
    anoms_a = client.get("/api/v1/anomalies", headers=headers_a).json()["items"]
    assert len(anoms_a) >= 1
    anom_id = anoms_a[0]["id"]
    r_ins = client.get(f"/api/v1/analytics/anomalies/{anom_id}/insights", headers=headers_a)
    assert r_ins.status_code == 200
    ins = r_ins.json()
    assert ins["anomaly_id"] == anom_id
    assert len(ins["feature_contributions"]) >= 4
    assert any(f["flag"] == "5xx_status" for f in ins["flag_explanations"])

    # Cross-user isolation: User B sees 0 requests and gets 404 on User A's anomaly insights
    d_b = client.get("/api/v1/analytics/overview?range=30d", headers=headers_b).json()
    assert d_b["total_requests"] == 0
    assert d_b["endpoints"] == []
    assert (
        client.get(f"/api/v1/analytics/anomalies/{anom_id}/insights", headers=headers_b).status_code
        == 404
    )
