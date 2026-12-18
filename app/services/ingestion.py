"""Log ingestion and endpoint statistics upsert service."""

from datetime import timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models.api_log import ApiLog
from app.models.endpoint import Endpoint
from app.schemas.log import (
    AnomalySummary,
    ApiLogCreate,
    BatchLogResponse,
    LogIngestResponse,
)
from app.services.anomaly import compute_db_global_stats, score_log
from app.services.model_registry import trigger_auto_train_if_needed
from app.services.notifications import create_notification_for_anomaly
from app.services.test_generator import create_test_case_for_anomaly

_SENSITIVE_HEADERS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
}


def _redact_headers(headers: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if headers is None:
        return None
    return {
        str(k): ("[REDACTED]" if str(k).lower() in _SENSITIVE_HEADERS else v)
        for k, v in headers.items()
    }


def ingest_log(
    session: Session,
    log_in: ApiLogCreate,
    user_id: Optional[int] = None,
    auto_train: bool = True,
    global_stats: Optional[Dict[str, Any]] = None,
) -> LogIngestResponse:
    """Ingest a single API log scoped to user_id, upsert endpoint stats, score anomaly, and auto-generate test case."""
    request_timestamp = log_in.request_timestamp
    if request_timestamp.tzinfo is None:
        request_timestamp = request_timestamp.replace(tzinfo=timezone.utc)
    request_hour = request_timestamp.astimezone(timezone.utc).hour

    db_log = ApiLog(
        user_id=user_id,
        method=log_in.method.upper(),
        endpoint=log_in.endpoint,
        status_code=log_in.status_code,
        latency_ms=log_in.latency_ms,
        payload_size_bytes=log_in.payload_size_bytes,
        request_hour=request_hour,
        request_timestamp=request_timestamp,
        ip_address=log_in.ip_address,
        request_headers=_redact_headers(log_in.request_headers),
        payload_preview=log_in.payload_preview,
    )
    session.add(db_log)
    session.flush()

    ep_query = session.query(Endpoint).filter(
        Endpoint.path == log_in.endpoint,
        Endpoint.method == db_log.method,
    )
    if user_id is not None:
        ep_query = ep_query.filter(Endpoint.user_id == user_id)
    else:
        ep_query = ep_query.filter(Endpoint.user_id.is_(None))
    endpoint_row = ep_query.first()

    if endpoint_row:
        endpoint_row.request_count += 1
        endpoint_row.last_seen = request_timestamp
        endpoint_row.avg_latency_ms = (
            (endpoint_row.avg_latency_ms * (endpoint_row.request_count - 1) + log_in.latency_ms)
            / endpoint_row.request_count
        )
        err_query = session.query(func.count(ApiLog.id)).filter(
            ApiLog.endpoint == log_in.endpoint,
            ApiLog.method == db_log.method,
            ApiLog.status_code >= 400,
        )
        if user_id is not None:
            err_query = err_query.filter(ApiLog.user_id == user_id)
        error_count = err_query.scalar() or 0
        endpoint_row.error_rate = (
            error_count / endpoint_row.request_count if endpoint_row.request_count > 0 else 0.0
        )
    else:
        endpoint_row = Endpoint(
            user_id=user_id,
            path=log_in.endpoint,
            method=db_log.method,
            first_seen=request_timestamp,
            last_seen=request_timestamp,
            request_count=1,
            avg_latency_ms=log_in.latency_ms,
            error_rate=1.0 if log_in.status_code >= 400 else 0.0,
            is_active=True,
        )
        session.add(endpoint_row)

    session.commit()
    session.refresh(db_log)
    session.refresh(endpoint_row)

    anomaly_row = score_log(
        session,
        db_log,
        endpoint=endpoint_row,
        user_id=user_id,
        global_stats=global_stats,
    )
    if anomaly_row.is_anomaly and user_id is not None:
        create_notification_for_anomaly(session, anomaly_row, user_id=user_id)

    test_case_id: Optional[int] = None
    if anomaly_row.is_anomaly and settings.AUTO_GENERATE_TEST_CASES:
        tc = create_test_case_for_anomaly(session, anomaly_row, user_id=user_id)
        test_case_id = tc.id

    if auto_train and user_id is not None:
        trigger_auto_train_if_needed(session, user_id=user_id)

    return LogIngestResponse(
        log_id=db_log.id,
        anomaly=AnomalySummary(
            score=anomaly_row.score,
            is_anomaly=anomaly_row.is_anomaly,
            flags=list(anomaly_row.flags or []),
        ),
        test_case_id=test_case_id,
    )


def ingest_logs_batch(
    session: Session,
    logs: List[ApiLogCreate],
    user_id: Optional[int] = None,
) -> BatchLogResponse:
    """Batch ingest API log entries scoped to user_id with cached global stats."""
    accepted = 0
    rejected = 0
    anomaly_count = 0

    cached_global_stats = compute_db_global_stats(session, user_id=user_id)

    for log_in in logs:
        try:
            res = ingest_log(
                session,
                log_in,
                user_id=user_id,
                auto_train=False,
                global_stats=cached_global_stats,
            )
            accepted += 1
            if res.anomaly and res.anomaly.is_anomaly:
                anomaly_count += 1
        except Exception:
            session.rollback()
            rejected += 1

    if accepted > 0 and user_id is not None:
        trigger_auto_train_if_needed(session, user_id=user_id)

    return BatchLogResponse(
        accepted=accepted,
        rejected=rejected,
        anomaly_count=anomaly_count,
    )
