"""API router for user-isolated endpoint analytics and explainable anomaly insights."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_session
from app.models.user import AppUser
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnomalyInsightsResponse,
    EndpointCompareResponse,
)
from app.services.analytics import (
    compare_endpoints,
    get_analytics_overview,
    get_anomaly_insights,
)
from app.services.auth import get_current_user

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    time_range: str = Query("24h", alias="range"),
    endpoint: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Return endpoint latency percentiles, status distribution, and time-series for current user."""
    return get_analytics_overview(
        session=session,
        user_id=current_user.id,
        time_range=time_range,
        endpoint=endpoint,
    )


@router.get("/compare", response_model=EndpointCompareResponse)
def analytics_compare(
    endpoints: str = Query(..., description="Comma-separated endpoint paths to compare"),
    time_range: str = Query("7d", alias="range"),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Compare historical latency and error trends across selected endpoints for current user."""
    endpoint_list = [e.strip() for e in endpoints.split(",") if e.strip()]
    return compare_endpoints(
        session=session,
        user_id=current_user.id,
        endpoints=endpoint_list,
        time_range=time_range,
    )


@router.get("/anomalies/{anomaly_id}/insights", response_model=AnomalyInsightsResponse)
def anomaly_insights(
    anomaly_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Return explainable feature contributions and rule flag details for an anomaly."""
    return get_anomaly_insights(
        session=session,
        user_id=current_user.id,
        anomaly_id=anomaly_id,
    )
