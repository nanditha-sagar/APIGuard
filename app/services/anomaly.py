"""Anomaly detection service for APIGuard.

Combines Isolation Forest ML scoring (via ModelRegistry) with
explainable rule-based flags and cold-start fallback.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union

import numpy as np
from sqlalchemy.orm import Session

from app.config import settings
from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.endpoint import Endpoint
from app.services.features import build_feature_vector
from app.services import model_registry as model_registry_module
from app.services.model_registry import ModelRegistry


def _extract_log_fields(log: Union[ApiLog, Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize an ApiLog ORM instance or dict into a plain field dictionary."""
    if isinstance(log, dict):
        method = str(log.get("method") or "")
        endpoint = str(log.get("endpoint") or "")
        status_code = int(log.get("status_code") or 0)
        latency_ms = float(log.get("latency_ms") or 0.0)
        payload_size_bytes = int(log.get("payload_size_bytes") or 0)
        request_timestamp = log.get("request_timestamp")
        if log.get("request_hour") is not None:
            request_hour = int(log["request_hour"])
        elif isinstance(request_timestamp, datetime):
            request_hour = request_timestamp.hour
        elif isinstance(request_timestamp, str) and request_timestamp.strip():
            request_hour = datetime.fromisoformat(
                request_timestamp.strip().replace("Z", "+00:00")
            ).hour
        else:
            request_hour = 0
        return {
            "method": method,
            "endpoint": endpoint,
            "status_code": status_code,
            "latency_ms": latency_ms,
            "payload_size_bytes": payload_size_bytes,
            "request_hour": request_hour,
            "request_timestamp": request_timestamp,
        }

    return {
        "method": log.method,
        "endpoint": log.endpoint,
        "status_code": int(log.status_code),
        "latency_ms": float(log.latency_ms),
        "payload_size_bytes": int(log.payload_size_bytes or 0),
        "request_hour": int(log.request_hour),
        "request_timestamp": log.request_timestamp,
    }


def _extract_endpoint_fields(
    endpoint_stats: Optional[Union[Endpoint, Dict[str, Any]]],
) -> Optional[Dict[str, float]]:
    """Normalize an Endpoint ORM instance or dict into numeric stats."""
    if endpoint_stats is None:
        return None
    if isinstance(endpoint_stats, dict):
        return {
            "avg_latency_ms": float(endpoint_stats.get("avg_latency_ms") or 0.0),
            "request_count": float(endpoint_stats.get("request_count", endpoint_stats.get("count", 0)) or 0),
            "error_rate": float(endpoint_stats.get("error_rate") or 0.0),
        }
    return {
        "avg_latency_ms": float(endpoint_stats.avg_latency_ms or 0.0),
        "request_count": float(endpoint_stats.request_count or 0),
        "error_rate": float(endpoint_stats.error_rate or 0.0),
    }


def compute_flags(
    log: Union[ApiLog, Dict[str, Any]],
    endpoint_stats: Optional[Union[Endpoint, Dict[str, Any]]] = None,
    global_stats: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Compute explainable rule-based anomaly flags for a single request log."""
    l = _extract_log_fields(log)
    ep = _extract_endpoint_fields(endpoint_stats)
    gl = global_stats or {}

    flags: List[str] = []
    latency_ms = l["latency_ms"]
    status_code = l["status_code"]
    payload_size = l["payload_size_bytes"]
    hour = l["request_hour"]
    method = l["method"].upper().strip()

    if ep is not None:
        if ep["avg_latency_ms"] > 0 and latency_ms > 3.0 * ep["avg_latency_ms"] and latency_ms > 1000.0:
            flags.append("high_latency")

    if latency_ms > 10_000.0:
        flags.append("extreme_latency")

    if status_code >= 500:
        flags.append("5xx_status")
    elif 400 <= status_code < 500:
        flags.append("4xx_status")

    if hour < 6 or hour >= 23:
        flags.append("unusual_hour")

    if payload_size > 100_000:
        flags.append("large_payload")

    if ep is None or ep["request_count"] < 5:
        flags.append("rare_endpoint")

    if method == "GET" and payload_size > 1024:
        flags.append("method_mismatch")

    if ep is not None and ep["error_rate"] > 0.2:
        flags.append("high_error_rate_endpoint")

    p95_latency = float(gl.get("p95_latency_ms") or 0.0)
    if p95_latency > 0.0 and latency_ms > p95_latency:
        flags.append("latency_spike")

    p95_payload = float(gl.get("p95_payload_bytes") or 0.0)
    if p95_payload > 0.0 and payload_size > p95_payload:
        flags.append("payload_spike")

    return flags


def compute_db_global_stats(
    session: Session,
    window_size: int = 1000,
    user_id: Optional[int] = None,
) -> Dict[str, float]:
    """Compute global latency and payload statistics from recent logs (scoped to user_id)."""
    query = session.query(ApiLog.latency_ms, ApiLog.payload_size_bytes)
    if user_id is not None:
        query = query.filter(ApiLog.user_id == user_id)

    rows = (
        query.order_by(ApiLog.id.desc())
        .limit(window_size)
        .all()
    )
    if not rows:
        return {
            "avg_latency_ms": 0.0,
            "avg_payload_bytes": 0.0,
            "p95_latency_ms": 0.0,
            "p95_payload_bytes": 0.0,
        }

    latencies = np.array([float(r[0] or 0.0) for r in rows], dtype=float)
    payloads = np.array([float(r[1] or 0.0) for r in rows], dtype=float)
    return {
        "avg_latency_ms": float(np.mean(latencies)),
        "avg_payload_bytes": float(np.mean(payloads)),
        "p95_latency_ms": float(np.percentile(latencies, 95)),
        "p95_payload_bytes": float(np.percentile(payloads, 95)),
    }


def score_log(
    session: Session,
    log: ApiLog,
    endpoint: Optional[Endpoint] = None,
    model_registry: Optional[ModelRegistry] = None,
    global_stats: Optional[Dict[str, Any]] = None,
    auto_load: bool = True,
    user_id: Optional[int] = None,
) -> AnomalyScore:
    """Score an ApiLog using Isolation Forest + rule flags and persist AnomalyScore."""
    resolved_user_id = user_id if user_id is not None else getattr(log, "user_id", None)
    if model_registry is not None:
        reg = model_registry
    elif resolved_user_id is not None:
        reg = model_registry_module.get_user_registry(resolved_user_id)
    else:
        reg = model_registry_module.registry

    if auto_load and not reg.is_loaded():
        reg.load()

    if endpoint is None:
        ep_query = session.query(Endpoint).filter(
            Endpoint.path == log.endpoint,
            Endpoint.method == log.method,
        )
        if resolved_user_id is not None:
            ep_query = ep_query.filter(Endpoint.user_id == resolved_user_id)
        endpoint = ep_query.first()

    meta = reg.get_metadata() if reg.is_loaded() else {}
    resolved_global_stats = (
        global_stats
        if global_stats is not None
        else meta.get("global_stats") or compute_db_global_stats(session, user_id=resolved_user_id)
    )

    flags = compute_flags(log, endpoint_stats=endpoint, global_stats=resolved_global_stats)

    if reg.is_loaded():
        model = reg.get_model()
        scaler = reg.get_scaler()
        log_dict = _extract_log_fields(log)
        vec = build_feature_vector(
            log_dict,
            endpoint_stats=meta.get("endpoint_stats"),
            global_stats=resolved_global_stats,
            scaler=scaler,
        )
        raw_score = float(-model.decision_function(vec.reshape(1, -1))[0])
        score = reg.normalize_score(raw_score)
        threshold = float(meta.get("threshold", 0.0))
        model_is_anomaly = raw_score > threshold
        model_version = meta.get("model_version")
    else:
        score = float(min(1.0, len(flags) / 5.0))
        model_is_anomaly = False
        model_version = None

    is_anomaly = bool(model_is_anomaly or len(flags) >= settings.RULE_FLAG_THRESHOLD)

    existing = (
        session.query(AnomalyScore)
        .filter(AnomalyScore.log_id == log.id)
        .first()
    )
    if existing is not None:
        existing.user_id = resolved_user_id
        existing.score = score
        existing.is_anomaly = is_anomaly
        existing.flags = flags
        existing.model_version = model_version
        anomaly_row = existing
    else:
        anomaly_row = AnomalyScore(
            user_id=resolved_user_id,
            log_id=log.id,
            score=score,
            is_anomaly=is_anomaly,
            flags=flags,
            model_version=model_version,
        )
        session.add(anomaly_row)

    session.commit()
    session.refresh(anomaly_row)
    return anomaly_row
