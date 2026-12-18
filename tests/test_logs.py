"""API and end-to-end integration tests for APIGuard."""


def test_empty_database_responses(auth_client):
    r_logs = auth_client.get("/api/v1/logs")
    assert r_logs.status_code == 200
    assert r_logs.json() == {"page": 1, "page_size": 20, "total": 0, "items": []}

    r_anoms = auth_client.get("/api/v1/anomalies")
    assert r_anoms.status_code == 200
    assert r_anoms.json()["total"] == 0

    r_tc = auth_client.get("/api/v1/test-cases")
    assert r_tc.status_code == 200
    assert r_tc.json()["total"] == 0

    r_stats = auth_client.get("/api/v1/stats")
    assert r_stats.status_code == 200
    assert r_stats.json()["total_logs"] == 0
    assert r_stats.json()["anomaly_rate"] == 0.0

    r_status = auth_client.get("/api/v1/model/status")
    assert r_status.status_code == 200
    assert r_status.json()["loaded"] is False


def test_single_batch_limits_and_null_fields(auth_client):
    # Minimal payload with optional fields omitted
    minimal = {
        "method": "GET",
        "endpoint": "/api/v1/products",
        "status_code": 200,
        "latency_ms": 95.0,
        "request_timestamp": "2025-01-15T14:00:00Z",
    }
    for _ in range(5):
        r = auth_client.post("/api/v1/logs", json=minimal)
        assert r.status_code == 201
    assert r.json()["anomaly"]["is_anomaly"] is False
    assert r.json()["test_case_id"] is None

    # Invalid payload -> 422
    r_bad = auth_client.post(
        "/api/v1/logs",
        json={
            "method": "GET",
            "endpoint": "/x",
            "status_code": 999,
            "latency_ms": -1,
            "request_timestamp": "2025-01-15T14:00:00Z",
        },
    )
    assert r_bad.status_code == 422

    # Batch > 1000 items -> 422
    oversized_batch = {"logs": [minimal] * 1001}
    r_over = auth_client.post("/api/v1/logs/batch", json=oversized_batch)
    assert r_over.status_code == 422


def test_end_to_end_ingest_train_score_and_generate(auth_client, seed_logs):
    # 1. Batch ingest seed logs
    r_batch = auth_client.post("/api/v1/logs/batch", json={"logs": seed_logs})
    assert r_batch.status_code == 201
    batch_data = r_batch.json()
    assert batch_data["accepted"] == len(seed_logs)
    assert batch_data["rejected"] == 0
    assert batch_data["anomaly_count"] >= 2

    # 2. Train Isolation Forest model via API
    r_train = auth_client.post("/api/v1/model/train", json={"window_size": 100, "contamination": 0.1})
    assert r_train.status_code == 200
    train_data = r_train.json()
    assert train_data["trained_on"] == len(seed_logs)

    r_status = auth_client.get("/api/v1/model/status")
    assert r_status.status_code == 200
    assert r_status.json()["loaded"] is True
    assert r_status.json()["model_version"] == train_data["model_version"]

    # 3. Ingest a new anomalous request after model is trained
    anom_req = {
        "method": "POST",
        "endpoint": "/api/v1/orders",
        "status_code": 500,
        "latency_ms": 11500.0,
        "payload_size_bytes": 210000,
        "request_timestamp": "2025-01-15T03:00:00Z",
        "request_headers": {"content-type": "application/json"},
        "payload_preview": '{"item":"x"}',
    }
    r_ingest = auth_client.post("/api/v1/logs", json=anom_req)
    assert r_ingest.status_code == 201
    ingest_data = r_ingest.json()
    assert ingest_data["anomaly"]["is_anomaly"] is True
    assert "5xx_status" in ingest_data["anomaly"]["flags"]
    assert ingest_data["test_case_id"] is not None

    # 4. Query anomalies & verify ML model_version was recorded on the post-training log
    r_anoms = auth_client.get("/api/v1/anomalies?flag=5xx_status&endpoint=/api/v1/orders")
    assert r_anoms.status_code == 200
    items = r_anoms.json()["items"]
    assert len(items) >= 2
    assert items[0]["score"] >= items[1]["score"]
    post_train_item = next(item for item in items if item["log_id"] == ingest_data["log_id"])
    assert post_train_item["model_version"] == train_data["model_version"]
    assert post_train_item["log"]["endpoint"] == "/api/v1/orders"

    # 5. Anomaly detail & idempotent test-case generation
    anomaly_id = post_train_item["id"]
    r_detail = auth_client.get(f"/api/v1/anomalies/{anomaly_id}")
    assert r_detail.status_code == 200
    assert len(r_detail.json()["test_cases"]) == 1

    r_gen = auth_client.post(f"/api/v1/anomalies/{anomaly_id}/generate-test-case")
    assert r_gen.status_code == 201
    assert r_gen.json()["anomaly_id"] == anomaly_id

    # 6. Missing resources -> 404
    assert auth_client.get("/api/v1/anomalies/999999").status_code == 404
    assert auth_client.post("/api/v1/anomalies/999999/generate-test-case").status_code == 404

    # 7. Log filtering & test-case filtering
    r_logs = auth_client.get("/api/v1/logs?endpoint=/api/v1/orders&is_anomaly=true&page=1&page_size=5")
    assert r_logs.status_code == 200
    assert r_logs.json()["total"] >= 1

    r_tc = auth_client.get("/api/v1/test-cases?priority=high&test_type=negative")
    assert r_tc.status_code == 200
    assert r_tc.json()["total"] >= 1

    # 8. Stats endpoint
    r_stats = auth_client.get("/api/v1/stats")
    assert r_stats.status_code == 200
    stats = r_stats.json()
    assert stats["total_logs"] == len(seed_logs) + 1
    assert stats["total_anomalies"] >= 3
    assert "5xx_status" in stats["flag_distribution"]
    assert isinstance(stats["anomalies_by_hour"], dict)
