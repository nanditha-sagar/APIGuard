"""Tests for automatic, user-specific background ML training and retraining."""

from pathlib import Path
import threading
import time

from app.config import settings
from app.services import model_registry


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
    user_id = res.json()["user"]["id"]
    client.cookies.clear()
    return {"headers": {"Authorization": f"Bearer {token}"}, "user_id": user_id}


def _make_logs(n: int, start_min: int = 0):
    return [
        {
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": 100.0 + (i % 10),
            "payload_size_bytes": 256,
            "request_timestamp": f"2025-01-15T14:{(start_min + i) % 60:02d}:00Z",
        }
        for i in range(n)
    ]


def _wait_until_idle(client, headers, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status_data = client.get("/api/v1/model/status", headers=headers).json()
        if status_data["training_status"] != "training":
            return status_data
        time.sleep(0.05)
    raise AssertionError("Background training did not finish within timeout.")


def test_auto_initial_training_retraining_and_cross_user_isolation(client, monkeypatch):
    monkeypatch.setattr(settings, "AUTO_TRAIN_ENABLED", True)
    monkeypatch.setattr(settings, "AUTO_TRAIN_MIN_LOGS", 15)
    monkeypatch.setattr(settings, "AUTO_RETRAIN_INTERVAL", 10)

    user_a = _signup_and_login(client, "Auto User A", "autoa@example.com")
    user_b = _signup_and_login(client, "Auto User B", "autob@example.com")

    # Below threshold (10 logs): Cold Start, rule-based detection still works
    assert (
        client.post("/api/v1/logs/batch", json={"logs": _make_logs(10)}, headers=user_a["headers"]).status_code
        == 201
    )
    s0 = client.get("/api/v1/model/status", headers=user_a["headers"]).json()
    assert s0["loaded"] is False
    assert s0["training_status"] == "idle"
    assert s0["eligible_logs"] == 10
    assert s0["next_train_at"] == 15

    # Reach threshold (5 more -> 15 logs): triggers background initial training
    assert (
        client.post("/api/v1/logs/batch", json={"logs": _make_logs(5, start_min=10)}, headers=user_a["headers"]).status_code
        == 201
    )
    s1 = _wait_until_idle(client, user_a["headers"])
    assert s1["loaded"] is True
    assert s1["training_status"] == "idle"
    assert s1["trained_on"] == 15
    assert s1["eligible_logs"] == 15
    assert s1["next_train_at"] == 25
    v1 = s1["model_version"]
    assert v1 is not None

    # Artifacts saved in user-specific directory
    user_a_dir = Path(settings.MODEL_DIR) / f"user_{user_a['user_id']}"
    assert (user_a_dir / "model.joblib").exists()
    assert (user_a_dir / "scaler.joblib").exists()
    assert (user_a_dir / "metadata.joblib").exists()

    # User B remains completely isolated in Cold Start
    s_b = client.get("/api/v1/model/status", headers=user_b["headers"]).json()
    assert s_b["loaded"] is False
    assert s_b["training_status"] == "idle"
    assert s_b["eligible_logs"] == 0

    # Reach retrain threshold (10 more -> 25 logs): triggers automatic retraining
    assert (
        client.post("/api/v1/logs/batch", json={"logs": _make_logs(10, start_min=15)}, headers=user_a["headers"]).status_code
        == 201
    )
    s2 = _wait_until_idle(client, user_a["headers"])
    assert s2["loaded"] is True
    assert s2["trained_on"] == 25
    assert s2["model_version"] != v1


def test_duplicate_training_prevented_and_failed_retrain_preserves_model(client, monkeypatch):
    monkeypatch.setattr(settings, "AUTO_TRAIN_ENABLED", True)
    monkeypatch.setattr(settings, "AUTO_TRAIN_MIN_LOGS", 15)
    monkeypatch.setattr(settings, "AUTO_RETRAIN_INTERVAL", 10)

    user_a = _signup_and_login(client, "Conc User", "conc@example.com")
    assert (
        client.post("/api/v1/logs/batch", json={"logs": _make_logs(15)}, headers=user_a["headers"]).status_code
        == 201
    )
    s1 = _wait_until_idle(client, user_a["headers"])
    assert s1["loaded"] is True
    working_version = s1["model_version"]

    # Simulate an active training job: duplicate trigger and /model/train must be rejected
    reg = model_registry.get_user_registry(user_a["user_id"])
    assert reg.try_begin_training() is True
    try:
        r_dup = client.post(
            "/api/v1/model/train",
            json={"window_size": 100, "contamination": 0.05},
            headers=user_a["headers"],
        )
        assert r_dup.status_code == 409
    finally:
        reg.finish_training()

    # Simulate a failing background retrain -> preserves working model and sets training_status="failed"
    def failing_train(*args, **kwargs):
        raise RuntimeError("Simulated training failure")

    monkeypatch.setattr(reg, "train", failing_train)
    assert (
        client.post("/api/v1/logs/batch", json={"logs": _make_logs(10, start_min=20)}, headers=user_a["headers"]).status_code
        == 201
    )
    s_fail = _wait_until_idle(client, user_a["headers"])
    assert s_fail["training_status"] == "failed"
    assert "Simulated training failure" in (s_fail["last_error"] or "")
    assert s_fail["loaded"] is True
    assert s_fail["model_version"] == working_version
