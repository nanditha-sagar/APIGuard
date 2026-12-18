"""API router for log ingestion and querying (scoped to authenticated user)."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.user import AppUser
from app.schemas.log import (
    ApiLogCreate,
    ApiLogOut,
    BatchLogRequest,
    BatchLogResponse,
    LogIngestResponse,
    PaginatedLogsResponse,
)
from app.services.auth import get_current_user
from app.services.ingestion import ingest_log, ingest_logs_batch

router = APIRouter(prefix="/logs", tags=["logs"])


@router.post("", response_model=LogIngestResponse, status_code=status.HTTP_201_CREATED)
def create_log(
    log_in: ApiLogCreate,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Ingest a single API log entry for the current user."""
    try:
        return ingest_log(session, log_in, user_id=current_user.id)
    except Exception:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest log entry.",
        )


@router.post(
    "/batch",
    response_model=BatchLogResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_logs_batch(
    batch: BatchLogRequest,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Batch ingest up to 1000 API log entries for the current user."""
    return ingest_logs_batch(session, batch.logs, user_id=current_user.id)


@router.get("", response_model=PaginatedLogsResponse)
def list_logs(
    endpoint: Optional[str] = None,
    method: Optional[str] = None,
    status_code: Optional[int] = Query(None, ge=100, le=599),
    is_anomaly: Optional[bool] = None,
    from_dt: Optional[datetime] = Query(None, alias="from"),
    to_dt: Optional[datetime] = Query(None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.PAGINATION_DEFAULT_SIZE, ge=1, le=settings.PAGINATION_MAX_SIZE),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Query paginated API logs owned by the current user."""
    query = session.query(ApiLog).filter(ApiLog.user_id == current_user.id)

    if endpoint:
        query = query.filter(ApiLog.endpoint == endpoint)
    if method:
        query = query.filter(ApiLog.method == method.upper())
    if status_code is not None:
        query = query.filter(ApiLog.status_code == status_code)
    if is_anomaly is not None:
        query = query.join(ApiLog.anomaly_scores).filter(
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == is_anomaly,
        )
    if from_dt:
        query = query.filter(ApiLog.request_timestamp >= from_dt)
    if to_dt:
        query = query.filter(ApiLog.request_timestamp <= to_dt)

    total = query.count()
    rows = (
        query.order_by(ApiLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return PaginatedLogsResponse(
        page=page,
        page_size=page_size,
        total=total,
        items=[ApiLogOut.model_validate(row) for row in rows],
    )
