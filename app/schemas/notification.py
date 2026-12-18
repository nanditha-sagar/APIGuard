"""Pydantic v2 schemas for real-time anomaly notifications."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    id: int
    anomaly_id: int
    category: str
    title: str
    message: str
    is_read: bool
    created_at: datetime
    read_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class NotificationListResponse(BaseModel):
    page: int
    page_size: int
    total: int
    unread_count: int
    items: List[NotificationOut]
