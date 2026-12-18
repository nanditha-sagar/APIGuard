"""Real-time anomaly notification persistence, preference filtering, and SSE pub/sub."""

import asyncio
from datetime import datetime, timezone
import json
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.anomaly_score import AnomalyScore
from app.models.notification import Notification
from app.models.user_preference import UserPreference
from app.schemas.notification import NotificationOut

CATEGORY_HIGH_LATENCY = "High Latency"
CATEGORY_SERVER_ERRORS = "Server Errors"
CATEGORY_SUSPICIOUS = "Suspicious Requests"
CATEGORY_PAYLOAD = "Payload Anomalies"

ALL_CATEGORIES = [
    CATEGORY_HIGH_LATENCY,
    CATEGORY_SERVER_ERRORS,
    CATEGORY_SUSPICIOUS,
    CATEGORY_PAYLOAD,
]

DEFAULT_NOTIFICATION_PREFS: Dict[str, Any] = {
    "enabled": True,
    "min_score": 0.0,
    "categories": {cat: True for cat in ALL_CATEGORIES},
}

_sub_lock = threading.Lock()
_subscribers: Dict[int, Set[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}


def subscribe(user_id: int) -> Tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
    """Register an async SSE queue for user_id."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    entry = (loop, queue)
    with _sub_lock:
        _subscribers.setdefault(user_id, set()).add(entry)
    return entry


def unsubscribe(user_id: int, entry: Tuple[asyncio.AbstractEventLoop, asyncio.Queue]) -> None:
    """Unregister an SSE queue for user_id."""
    with _sub_lock:
        subs = _subscribers.get(user_id)
        if subs is not None:
            subs.discard(entry)
            if not subs:
                _subscribers.pop(user_id, None)


def publish_notification(user_id: int, notification: NotificationOut) -> None:
    """Push a notification event to all active SSE subscribers of user_id."""
    payload = notification.model_dump(mode="json")
    with _sub_lock:
        targets = list(_subscribers.get(user_id, ()))

    for loop, queue in targets:
        if loop.is_closed():
            continue

        def _put(q=queue, data=payload):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                pass

        try:
            loop.call_soon_threadsafe(_put)
        except RuntimeError:
            pass


def format_sse_event(event_name: str, data: Any) -> str:
    """Format a server-sent event frame."""
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


def classify_anomaly_category(flags: Optional[List[str]]) -> str:
    """Map anomaly flags to one of the four notification categories."""
    flag_set = set(flags or [])
    if "5xx_status" in flag_set or "high_error_rate_endpoint" in flag_set:
        return CATEGORY_SERVER_ERRORS
    if "extreme_latency" in flag_set or "high_latency" in flag_set or "latency_spike" in flag_set:
        return CATEGORY_HIGH_LATENCY
    if "large_payload" in flag_set or "payload_spike" in flag_set:
        return CATEGORY_PAYLOAD
    return CATEGORY_SUSPICIOUS


def get_notification_preferences(session: Session, user_id: int) -> Dict[str, Any]:
    """Load user notification preferences merged with defaults."""
    pref_row = (
        session.query(UserPreference)
        .filter(UserPreference.user_id == user_id)
        .first()
    )
    raw = (pref_row.preferences or {}).get("notifications", {}) if pref_row else {}
    cats = dict(DEFAULT_NOTIFICATION_PREFS["categories"])
    if isinstance(raw.get("categories"), dict):
        for k, v in raw["categories"].items():
            if k in cats:
                cats[k] = bool(v)
    return {
        "enabled": bool(raw.get("enabled", True)),
        "min_score": float(raw.get("min_score", 0.0)),
        "categories": cats,
    }


def create_notification_for_anomaly(
    session: Session,
    anomaly: AnomalyScore,
    user_id: Optional[int],
) -> Optional[Notification]:
    """Persist and broadcast a notification for an anomaly if enabled by user preferences."""
    if user_id is None or not anomaly.is_anomaly:
        return None

    category = classify_anomaly_category(anomaly.flags)
    prefs = get_notification_preferences(session, user_id)
    if not prefs["enabled"]:
        return None
    if float(anomaly.score) < float(prefs["min_score"]):
        return None
    if not prefs["categories"].get(category, True):
        return None

    existing = (
        session.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.anomaly_id == anomaly.id,
        )
        .first()
    )
    if existing is not None:
        return existing

    log = getattr(anomaly, "log", None)
    method = getattr(log, "method", "REQUEST")
    endpoint = getattr(log, "endpoint", "/unknown")
    status_code = getattr(log, "status_code", 0)
    flags_str = ", ".join(anomaly.flags or []) or "ml_anomaly"

    title = f"{category}: {method} {endpoint}"
    message = (
        f"Anomaly #{anomaly.id} detected (score {anomaly.score:.2f}, "
        f"status {status_code}, flags: {flags_str})."
    )

    row = Notification(
        user_id=user_id,
        anomaly_id=anomaly.id,
        category=category,
        title=title[:255],
        message=message,
        is_read=False,
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    publish_notification(user_id, NotificationOut.model_validate(row))
    return row


def mark_notification_read(session: Session, user_id: int, notification_id: int) -> Notification:
    """Mark a single notification owned by user_id as read."""
    row = (
        session.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification {notification_id} not found.",
        )
    if not row.is_read:
        row.is_read = True
        row.read_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(row)
    return row


def mark_all_notifications_read(session: Session, user_id: int) -> int:
    """Mark all unread notifications owned by user_id as read; returns updated count."""
    now = datetime.now(timezone.utc)
    updated = (
        session.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.is_read == False,  # noqa: E712
        )
        .update({"is_read": True, "read_at": now}, synchronize_session=False)
    )
    session.commit()
    return int(updated)
