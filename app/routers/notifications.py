"""API router for user-isolated anomaly notifications and real-time SSE stream."""

import asyncio
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.notification import Notification
from app.models.user import AppUser
from app.schemas.notification import NotificationListResponse, NotificationOut
from app.services.auth import get_current_user
from app.services.notifications import (
    format_sse_event,
    mark_all_notifications_read,
    mark_notification_read,
    subscribe,
    unsubscribe,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    unread_only: bool = False,
    category: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.PAGINATION_DEFAULT_SIZE, ge=1, le=settings.PAGINATION_MAX_SIZE),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """List paginated notifications owned by the current authenticated user."""
    base_q = session.query(Notification).filter(Notification.user_id == current_user.id)
    unread_count = (
        session.query(func.count(Notification.id))
        .filter(
            Notification.user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
        .scalar()
    ) or 0

    query = base_q
    if unread_only:
        query = query.filter(Notification.is_read == False)  # noqa: E712
    if category:
        query = query.filter(Notification.category == category)

    total = query.count()
    rows = (
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return NotificationListResponse(
        page=page,
        page_size=page_size,
        total=total,
        unread_count=int(unread_count),
        items=[NotificationOut.model_validate(r) for r in rows],
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
def read_notification(
    notification_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Mark a single notification owned by the current user as read."""
    row = mark_notification_read(session, current_user.id, notification_id)
    return NotificationOut.model_validate(row)


@router.post("/read-all", response_model=Dict[str, int])
def read_all_notifications(
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Mark all unread notifications owned by the current user as read."""
    updated = mark_all_notifications_read(session, current_user.id)
    return {"updated": updated}


@router.get("/stream")
async def stream_notifications(
    request: Request,
    current_user: AppUser = Depends(get_current_user),
):
    """Stream real-time anomaly notifications for the authenticated user via SSE."""
    entry = subscribe(current_user.id)
    _, queue = entry

    async def event_generator():
        try:
            yield format_sse_event("connected", {"user_id": current_user.id})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield format_sse_event("anomaly", payload)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe(current_user.id, entry)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
