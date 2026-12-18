"""Tests for real-time anomaly notifications, categories, preferences, SSE pub/sub, and isolation."""

import asyncio
from datetime import datetime, timezone

from app.database import get_session
from app.main import app
from app.models.anomaly_score import AnomalyScore
from app.models.notification import Notification
from app.services.notifications import (
    CATEGORY_HIGH_LATENCY,
    CATEGORY_PAYLOAD,
    CATEGORY_SERVER_ERRORS,
    CATEGORY_SUSPICIOUS,
    classify_anomaly_category,
    create_notification_for_anomaly,
    publish_notification,
    subscribe,
    unsubscribe,
)
from app.schemas.notification import NotificationOut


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


def test_category_classification():
    assert classify_anomaly_category(["5xx_status", "high_latency"]) == CATEGORY_SERVER_ERRORS
    assert classify_anomaly_category(["extreme_latency"]) == CATEGORY_HIGH_LATENCY
    assert classify_anomaly_category(["large_payload"]) == CATEGORY_PAYLOAD
    assert classify_anomaly_category(["unusual_hour", "rare_endpoint"]) == CATEGORY_SUSPICIOUS
    assert classify_anomaly_category([]) == CATEGORY_SUSPICIOUS


def test_notification_persistence_read_state_dedup_and_isolation(client):
    user_a = _signup_and_login(client, "Notif User A", "notifa@example.com")
    user_b = _signup_and_login(client, "Notif User B", "notifb@example.com")

    # Unauthenticated requests rejected (401)
    assert client.get("/api/v1/notifications").status_code == 401
    assert client.get("/api/v1/notifications/stream").status_code == 401
    assert client.post("/api/v1/notifications/1/read").status_code == 401

    # Ingest 2 anomalies for User A (Server Errors + High Latency)
    r1 = client.post(
        "/api/v1/logs",
        json={
            "method": "POST",
            "endpoint": "/api/v1/orders",
            "status_code": 500,
            "latency_ms": 4000.0,
            "payload_size_bytes": 256,
            "request_timestamp": "2025-01-15T03:00:00Z",
        },
        headers=user_a["headers"],
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/api/v1/logs",
        json={
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": 12000.0,
            "payload_size_bytes": 128,
            "request_timestamp": "2025-01-15T02:00:00Z",
        },
        headers=user_a["headers"],
    )
    assert r2.status_code == 201

    # User A sees 2 unread notifications; User B sees 0
    list_a = client.get("/api/v1/notifications", headers=user_a["headers"]).json()
    assert list_a["total"] == 2
    assert list_a["unread_count"] == 2
    categories = {n["category"] for n in list_a["items"]}
    assert CATEGORY_SERVER_ERRORS in categories
    assert CATEGORY_HIGH_LATENCY in categories

    list_b = client.get("/api/v1/notifications", headers=user_b["headers"]).json()
    assert list_b["total"] == 0
    assert list_b["unread_count"] == 0

    notif_id_a = list_a["items"][0]["id"]

    # User B cannot mark User A's notification as read (404)
    assert (
        client.post(f"/api/v1/notifications/{notif_id_a}/read", headers=user_b["headers"]).status_code
        == 404
    )

    # Duplicate prevention for same anomaly
    gen = app.dependency_overrides[get_session]()
    session = next(gen)
    try:
        anom = session.query(AnomalyScore).filter(AnomalyScore.user_id == user_a["user_id"]).first()
        n_dup = create_notification_for_anomaly(session, anom, user_id=user_a["user_id"])
        assert n_dup is not None
        assert (
            session.query(Notification)
            .filter(Notification.user_id == user_a["user_id"], Notification.anomaly_id == anom.id)
            .count()
            == 1
        )
    finally:
        try:
            next(gen)
        except StopIteration:
            pass

    # Mark single notification read
    r_read = client.post(f"/api/v1/notifications/{notif_id_a}/read", headers=user_a["headers"])
    assert r_read.status_code == 200
    assert r_read.json()["is_read"] is True
    assert client.get("/api/v1/notifications", headers=user_a["headers"]).json()["unread_count"] == 1

    # Mark all remaining read
    r_all = client.post("/api/v1/notifications/read-all", headers=user_a["headers"])
    assert r_all.status_code == 200
    assert r_all.json()["updated"] == 1
    assert client.get("/api/v1/notifications", headers=user_a["headers"]).json()["unread_count"] == 0


def test_notification_preferences_filtering(client):
    user_a = _signup_and_login(client, "Pref Notif", "prefnotif@example.com")

    # Disable Server Errors category
    r_pref = client.put(
        "/api/v1/auth/preferences",
        json={
            "preferences": {
                "notifications": {
                    "enabled": True,
                    "min_score": 0.0,
                    "categories": {
                        "High Latency": True,
                        "Server Errors": False,
                        "Suspicious Requests": True,
                        "Payload Anomalies": True,
                    },
                }
            }
        },
        headers=user_a["headers"],
    )
    assert r_pref.status_code == 200

    # Server Error anomaly should NOT create a notification
    assert (
        client.post(
            "/api/v1/logs",
            json={
                "method": "POST",
                "endpoint": "/api/v1/orders",
                "status_code": 500,
                "latency_ms": 4000.0,
                "payload_size_bytes": 256,
                "request_timestamp": "2025-01-15T03:00:00Z",
            },
            headers=user_a["headers"],
        ).status_code
        == 201
    )
    assert client.get("/api/v1/notifications", headers=user_a["headers"]).json()["total"] == 0

    # Payload Anomaly SHOULD create a notification
    assert (
        client.post(
            "/api/v1/logs",
            json={
                "method": "POST",
                "endpoint": "/api/v1/upload",
                "status_code": 200,
                "latency_ms": 200.0,
                "payload_size_bytes": 250000,
                "request_timestamp": "2025-01-15T14:00:00Z",
            },
            headers=user_a["headers"],
        ).status_code
        == 201
    )
    res = client.get("/api/v1/notifications", headers=user_a["headers"]).json()
    assert res["total"] == 1
    assert res["items"][0]["category"] == CATEGORY_PAYLOAD


def test_realtime_pubsub_user_isolation():
    async def _run():
        entry_a = subscribe(101)
        entry_b = subscribe(202)
        try:
            sample = NotificationOut(
                id=1,
                anomaly_id=10,
                category=CATEGORY_SERVER_ERRORS,
                title="Server Errors: POST /orders",
                message="500 error",
                is_read=False,
                created_at=datetime.now(timezone.utc),
            )
            publish_notification(101, sample)
            await asyncio.sleep(0.01)

            assert entry_a[1].qsize() == 1
            assert entry_b[1].qsize() == 0
            received = entry_a[1].get_nowait()
            assert received["anomaly_id"] == 10
        finally:
            unsubscribe(101, entry_a)
            unsubscribe(202, entry_b)

    asyncio.run(_run())
