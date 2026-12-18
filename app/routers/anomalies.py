"""API router for anomaly querying and test case generation (scoped to authenticated user)."""

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_session
from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.user import AppUser
from app.schemas.anomaly import AnomalyDetail, AnomalyOut
from app.schemas.test_case import TestCaseOut
from app.services.auth import get_current_user
from app.services.test_generator import create_test_case_for_anomaly

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("", response_model=Dict[str, Any])
def list_anomalies(
    flag: Optional[str] = None,
    endpoint: Optional[str] = None,
    min_score: Optional[float] = Query(None, ge=0.0, le=1.0),
    from_dt: Optional[datetime] = Query(None, alias="from"),
    to_dt: Optional[datetime] = Query(None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.PAGINATION_DEFAULT_SIZE, ge=1, le=settings.PAGINATION_MAX_SIZE),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """List detected anomalies for the current user ordered by score descending."""
    query = (
        session.query(AnomalyScore)
        .options(joinedload(AnomalyScore.log))
        .join(AnomalyScore.log)
        .filter(
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == True,  # noqa: E712
        )
    )

    if endpoint:
        query = query.filter(ApiLog.endpoint == endpoint)
    if min_score is not None:
        query = query.filter(AnomalyScore.score >= min_score)
    if from_dt:
        query = query.filter(ApiLog.request_timestamp >= from_dt)
    if to_dt:
        query = query.filter(ApiLog.request_timestamp <= to_dt)

    query = query.order_by(AnomalyScore.score.desc(), AnomalyScore.id.desc())

    if flag:
        matching = [row for row in query.limit(5000).all() if flag in (row.flags or [])]
        total = len(matching)
        start = (page - 1) * page_size
        rows = matching[start : start + page_size]
    else:
        total = query.count()
        rows = query.offset((page - 1) * page_size).limit(page_size).all()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": [AnomalyOut.model_validate(row) for row in rows],
    }


@router.get("/{anomaly_id}", response_model=AnomalyDetail)
def get_anomaly(
    anomaly_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Get a single anomaly owned by the current user."""
    anomaly = (
        session.query(AnomalyScore)
        .options(joinedload(AnomalyScore.log), joinedload(AnomalyScore.test_cases))
        .filter(
            AnomalyScore.id == anomaly_id,
            AnomalyScore.user_id == current_user.id,
        )
        .first()
    )
    if anomaly is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Anomaly {anomaly_id} not found.",
        )
    return AnomalyDetail.model_validate(anomaly)


@router.post(
    "/{anomaly_id}/generate-test-case",
    response_model=TestCaseOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_test_case_endpoint(
    anomaly_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Generate (or return existing) test case suggestion for an anomaly owned by the current user."""
    anomaly = (
        session.query(AnomalyScore)
        .options(joinedload(AnomalyScore.log))
        .filter(
            AnomalyScore.id == anomaly_id,
            AnomalyScore.user_id == current_user.id,
        )
        .first()
    )
    if anomaly is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Anomaly {anomaly_id} not found.",
        )
    tc = create_test_case_for_anomaly(session, anomaly, user_id=current_user.id)
    return TestCaseOut.model_validate(tc)
