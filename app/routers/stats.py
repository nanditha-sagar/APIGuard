"""API router for per-user dashboard summary statistics."""

from collections import Counter
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_session
from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.user import AppUser
from app.services.auth import get_current_user

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("", response_model=Dict[str, Any])
def get_stats(
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Return aggregated API log and anomaly statistics for the current user."""
    total_logs = (
        session.query(func.count(ApiLog.id))
        .filter(ApiLog.user_id == current_user.id)
        .scalar()
    ) or 0
    total_anomalies = (
        session.query(func.count(AnomalyScore.id))
        .filter(
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == True,  # noqa: E712
        )
        .scalar()
    ) or 0
    anomaly_rate = round(total_anomalies / total_logs, 4) if total_logs > 0 else 0.0

    top_endpoints_rows = (
        session.query(ApiLog.endpoint, func.count(AnomalyScore.id).label("anomaly_count"))
        .join(AnomalyScore, AnomalyScore.log_id == ApiLog.id)
        .filter(
            ApiLog.user_id == current_user.id,
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == True,  # noqa: E712
        )
        .group_by(ApiLog.endpoint)
        .order_by(func.count(AnomalyScore.id).desc())
        .limit(10)
        .all()
    )
    top_flagged_endpoints: List[Dict[str, Any]] = [
        {"endpoint": ep, "anomaly_count": int(cnt)} for ep, cnt in top_endpoints_rows
    ]

    flag_counter: Counter = Counter()
    anomaly_flags = (
        session.query(AnomalyScore.flags)
        .filter(
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == True,  # noqa: E712
        )
        .all()
    )
    for (flags,) in anomaly_flags:
        if isinstance(flags, list):
            flag_counter.update(flags)

    hour_rows = (
        session.query(ApiLog.request_hour, func.count(AnomalyScore.id))
        .join(AnomalyScore, AnomalyScore.log_id == ApiLog.id)
        .filter(
            ApiLog.user_id == current_user.id,
            AnomalyScore.user_id == current_user.id,
            AnomalyScore.is_anomaly == True,  # noqa: E712
        )
        .group_by(ApiLog.request_hour)
        .order_by(ApiLog.request_hour.asc())
        .all()
    )
    anomalies_by_hour = {str(hour): int(cnt) for hour, cnt in hour_rows}

    return {
        "total_logs": int(total_logs),
        "total_anomalies": int(total_anomalies),
        "anomaly_rate": anomaly_rate,
        "top_flagged_endpoints": top_flagged_endpoints,
        "flag_distribution": dict(flag_counter),
        "anomalies_by_hour": anomalies_by_hour,
    }
