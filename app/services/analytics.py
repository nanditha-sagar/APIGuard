"""Advanced API analytics, latency percentiles, time-series, and explainable anomaly insights."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
import numpy as np
from sqlalchemy.orm import Session, joinedload

from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.endpoint import Endpoint
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnomalyInsightsResponse,
    EndpointCompareResponse,
    EndpointComparisonSeries,
    EndpointLatencyMetrics,
    FeatureContribution,
    RuleFlagExplanation,
    StatusDistribution,
    TimeSeriesPoint,
)
from app.services.anomaly import compute_db_global_stats
from app.services.model_registry import get_user_registry

RANGE_DELTAS: Dict[str, timedelta] = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}

FLAG_DESCRIPTIONS: Dict[str, Tuple[str, str]] = {
    "extreme_latency": ("high", "Response latency exceeded 10,000 ms."),
    "high_latency": ("high", "Latency exceeded 3x the endpoint average and 1,000 ms."),
    "5xx_status": ("high", "Server returned a 5xx internal error status code."),
    "4xx_status": ("medium", "Client/request error status code (400-499) returned."),
    "large_payload": ("medium", "Payload size exceeded 100,000 bytes."),
    "unusual_hour": ("low", "Request occurred during off-hours (before 06:00 or >= 23:00 UTC)."),
    "rare_endpoint": ("low", "Endpoint has fewer than 5 recorded requests."),
    "method_mismatch": ("low", "GET request carried a payload larger than 1,024 bytes."),
    "high_error_rate_endpoint": ("medium", "Endpoint historical error rate exceeds 20%."),
    "latency_spike": ("medium", "Latency exceeded the user's global P95 latency."),
    "payload_spike": ("medium", "Payload size exceeded the user's global P95 payload size."),
}


def _resolve_cutoff(time_range: str) -> datetime:
    if time_range not in RANGE_DELTAS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid range '{time_range}'. Supported: 1h, 24h, 7d, 30d.",
        )
    return datetime.now(timezone.utc) - RANGE_DELTAS[time_range]


def _bucket_key(ts: datetime, time_range: str) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    if time_range == "1h":
        minute_bucket = (ts.minute // 5) * 5
        return ts.strftime("%Y-%m-%d %H:") + f"{minute_bucket:02d}"
    if time_range == "24h":
        return ts.strftime("%Y-%m-%d %H:00")
    return ts.strftime("%Y-%m-%d")


def _compute_endpoint_metrics(
    endpoint: str,
    method: str,
    rows: List[Tuple[float, int, bool]],
) -> EndpointLatencyMetrics:
    latencies = np.array([r[0] for r in rows], dtype=float)
    count = len(rows)
    error_count = sum(1 for _, st, _ in rows if st >= 400)
    anomaly_count = sum(1 for _, _, is_anom in rows if is_anom)
    return EndpointLatencyMetrics(
        endpoint=endpoint,
        method=method,
        request_count=count,
        avg_latency_ms=round(float(np.mean(latencies)), 2),
        median_latency_ms=round(float(np.percentile(latencies, 50)), 2),
        p95_latency_ms=round(float(np.percentile(latencies, 95)), 2),
        p99_latency_ms=round(float(np.percentile(latencies, 99)), 2),
        error_count=error_count,
        error_rate=round(error_count / count, 4) if count > 0 else 0.0,
        anomaly_count=anomaly_count,
    )


def _build_timeseries(
    rows: List[Tuple[datetime, float, int, bool]],
    time_range: str,
) -> List[TimeSeriesPoint]:
    buckets: Dict[str, List[Tuple[float, int, bool]]] = defaultdict(list)
    for ts, lat, st, is_anom in rows:
        buckets[_bucket_key(ts, time_range)].append((lat, st, is_anom))

    points: List[TimeSeriesPoint] = []
    for key in sorted(buckets.keys()):
        b_rows = buckets[key]
        lats = [r[0] for r in b_rows]
        points.append(
            TimeSeriesPoint(
                bucket=key,
                request_count=len(b_rows),
                avg_latency_ms=round(float(np.mean(lats)), 2),
                error_count=sum(1 for _, st, _ in b_rows if st >= 400),
                anomaly_count=sum(1 for _, _, is_anom in b_rows if is_anom),
            )
        )
    return points


def get_analytics_overview(
    session: Session,
    user_id: int,
    time_range: str = "24h",
    endpoint: Optional[str] = None,
) -> AnalyticsOverviewResponse:
    """Compute user-isolated endpoint performance, status distribution, and time-series."""
    cutoff = _resolve_cutoff(time_range)

    query = (
        session.query(
            ApiLog.endpoint,
            ApiLog.method,
            ApiLog.latency_ms,
            ApiLog.status_code,
            ApiLog.request_timestamp,
            AnomalyScore.is_anomaly,
        )
        .outerjoin(AnomalyScore, AnomalyScore.log_id == ApiLog.id)
        .filter(
            ApiLog.user_id == user_id,
            ApiLog.request_timestamp >= cutoff,
        )
    )
    if endpoint:
        query = query.filter(ApiLog.endpoint == endpoint)

    raw_rows = query.order_by(ApiLog.request_timestamp.asc()).all()
    if not raw_rows:
        return AnalyticsOverviewResponse(
            range=time_range,
            total_requests=0,
            total_errors=0,
            error_rate=0.0,
            avg_latency_ms=0.0,
            p95_latency_ms=0.0,
            p99_latency_ms=0.0,
            status_distribution=StatusDistribution(
                groups={"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0},
                by_code={},
            ),
            endpoints=[],
            slowest_endpoints=[],
            failing_endpoints=[],
            timeseries=[],
        )

    all_latencies = np.array([float(r[2]) for r in raw_rows], dtype=float)
    total_requests = len(raw_rows)
    total_errors = sum(1 for r in raw_rows if int(r[3]) >= 400)

    groups = {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0}
    by_code: Counter = Counter()
    by_endpoint: Dict[Tuple[str, str], List[Tuple[float, int, bool]]] = defaultdict(list)
    ts_rows: List[Tuple[datetime, float, int, bool]] = []

    for ep, method, lat, st, ts, is_anom in raw_rows:
        st_int = int(st)
        lat_f = float(lat)
        anom_b = bool(is_anom)
        by_code[str(st_int)] += 1
        if 200 <= st_int < 300:
            groups["2xx"] += 1
        elif 300 <= st_int < 400:
            groups["3xx"] += 1
        elif 400 <= st_int < 500:
            groups["4xx"] += 1
        elif st_int >= 500:
            groups["5xx"] += 1

        by_endpoint[(ep, method)].append((lat_f, st_int, anom_b))
        ts_rows.append((ts, lat_f, st_int, anom_b))

    endpoints = [
        _compute_endpoint_metrics(ep, method, ep_rows)
        for (ep, method), ep_rows in by_endpoint.items()
    ]
    endpoints.sort(key=lambda e: e.request_count, reverse=True)

    slowest = sorted(endpoints, key=lambda e: e.p95_latency_ms, reverse=True)[:5]
    failing = sorted(
        [e for e in endpoints if e.error_count > 0],
        key=lambda e: (e.error_rate, e.error_count),
        reverse=True,
    )[:5]

    return AnalyticsOverviewResponse(
        range=time_range,
        total_requests=total_requests,
        total_errors=total_errors,
        error_rate=round(total_errors / total_requests, 4),
        avg_latency_ms=round(float(np.mean(all_latencies)), 2),
        p95_latency_ms=round(float(np.percentile(all_latencies, 95)), 2),
        p99_latency_ms=round(float(np.percentile(all_latencies, 99)), 2),
        status_distribution=StatusDistribution(groups=groups, by_code=dict(by_code)),
        endpoints=endpoints,
        slowest_endpoints=slowest,
        failing_endpoints=failing,
        timeseries=_build_timeseries(ts_rows, time_range),
    )


def compare_endpoints(
    session: Session,
    user_id: int,
    endpoints: List[str],
    time_range: str = "7d",
) -> EndpointCompareResponse:
    """Compare historical latency and error trends across selected endpoints for user_id."""
    cutoff = _resolve_cutoff(time_range)
    selected = [ep.strip() for ep in endpoints if ep.strip()][:5]
    if not selected:
        return EndpointCompareResponse(range=time_range, series=[])

    rows = (
        session.query(
            ApiLog.endpoint,
            ApiLog.method,
            ApiLog.latency_ms,
            ApiLog.status_code,
            ApiLog.request_timestamp,
            AnomalyScore.is_anomaly,
        )
        .outerjoin(AnomalyScore, AnomalyScore.log_id == ApiLog.id)
        .filter(
            ApiLog.user_id == user_id,
            ApiLog.request_timestamp >= cutoff,
            ApiLog.endpoint.in_(selected),
        )
        .order_by(ApiLog.request_timestamp.asc())
        .all()
    )

    grouped: Dict[str, List[Tuple[str, float, int, datetime, bool]]] = defaultdict(list)
    for ep, method, lat, st, ts, is_anom in rows:
        grouped[ep].append((method, float(lat), int(st), ts, bool(is_anom)))

    series: List[EndpointComparisonSeries] = []
    for ep in selected:
        ep_rows = grouped.get(ep, [])
        if not ep_rows:
            continue
        primary_method = Counter(r[0] for r in ep_rows).most_common(1)[0][0]
        metrics = _compute_endpoint_metrics(
            ep,
            primary_method,
            [(r[1], r[2], r[4]) for r in ep_rows],
        )
        ts_series = _build_timeseries(
            [(r[3], r[1], r[2], r[4]) for r in ep_rows],
            time_range,
        )
        series.append(
            EndpointComparisonSeries(
                endpoint=ep,
                metrics=metrics,
                timeseries=ts_series,
            )
        )

    return EndpointCompareResponse(range=time_range, series=series)


def get_anomaly_insights(
    session: Session,
    user_id: int,
    anomaly_id: int,
) -> AnomalyInsightsResponse:
    """Compute explainable feature contributions and rule explanations for a user's anomaly."""
    anomaly = (
        session.query(AnomalyScore)
        .options(joinedload(AnomalyScore.log))
        .filter(
            AnomalyScore.id == anomaly_id,
            AnomalyScore.user_id == user_id,
        )
        .first()
    )
    if anomaly is None or anomaly.log is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Anomaly {anomaly_id} not found.",
        )

    log = anomaly.log
    endpoint_row = (
        session.query(Endpoint)
        .filter(
            Endpoint.user_id == user_id,
            Endpoint.path == log.endpoint,
            Endpoint.method == log.method,
        )
        .first()
    )

    reg = get_user_registry(user_id)
    meta = reg.get_metadata() if reg.is_loaded() else {}
    global_stats = meta.get("global_stats") or compute_db_global_stats(session, user_id=user_id)

    ep_avg_lat = float(endpoint_row.avg_latency_ms) if endpoint_row and endpoint_row.avg_latency_ms > 0 else float(global_stats.get("avg_latency_ms") or 1.0)
    gl_avg_payload = float(global_stats.get("avg_payload_bytes") or 1.0)
    ep_count = int(endpoint_row.request_count) if endpoint_row else 1

    contributions: List[FeatureContribution] = []

    lat_ratio = float(log.latency_ms) / max(ep_avg_lat, 1.0)
    contributions.append(
        FeatureContribution(
            feature="latency_ratio_to_endpoint_avg",
            label="Response Latency vs Baseline",
            value=round(float(log.latency_ms), 2),
            baseline=round(ep_avg_lat, 2),
            contribution_score=round(min(1.0, max(0.0, (lat_ratio - 1.0) / 5.0)), 3),
            reason=f"Latency {log.latency_ms:.1f} ms is {lat_ratio:.1f}x the endpoint average ({ep_avg_lat:.1f} ms).",
        )
    )

    payload_ratio = float(log.payload_size_bytes or 0) / max(gl_avg_payload, 1.0)
    contributions.append(
        FeatureContribution(
            feature="payload_size_ratio_to_endpoint_avg",
            label="Payload Size vs Baseline",
            value=float(log.payload_size_bytes or 0),
            baseline=round(gl_avg_payload, 2),
            contribution_score=round(min(1.0, max(0.0, (payload_ratio - 1.0) / 5.0)), 3),
            reason=f"Payload {log.payload_size_bytes or 0} B is {payload_ratio:.1f}x the baseline average ({gl_avg_payload:.1f} B).",
        )
    )

    status_contrib = 1.0 if log.status_code >= 500 else (0.6 if log.status_code >= 400 else 0.0)
    contributions.append(
        FeatureContribution(
            feature="status_code",
            label="HTTP Status Code",
            value=float(log.status_code),
            baseline=200.0,
            contribution_score=status_contrib,
            reason=f"Returned HTTP {log.status_code} ({'server error' if log.status_code >= 500 else 'client error' if log.status_code >= 400 else 'success'}).",
        )
    )

    is_off_hours = log.request_hour < 6 or log.request_hour >= 23
    contributions.append(
        FeatureContribution(
            feature="hour_sin",
            label="Request Hour (UTC)",
            value=float(log.request_hour),
            baseline=12.0,
            contribution_score=0.5 if is_off_hours else 0.0,
            reason=f"Occurred at {log.request_hour:02d}:00 UTC ({'off-hours window' if is_off_hours else 'normal hours'}).",
        )
    )

    contributions.append(
        FeatureContribution(
            feature="endpoint_freq",
            label="Endpoint Request Count",
            value=float(ep_count),
            baseline=5.0,
            contribution_score=0.4 if ep_count < 5 else 0.0,
            reason=f"Endpoint seen {ep_count} time(s) in your workspace.",
        )
    )

    contributions.sort(key=lambda c: c.contribution_score, reverse=True)

    flag_explanations = [
        RuleFlagExplanation(
            flag=flag,
            severity=FLAG_DESCRIPTIONS.get(flag, ("low", f"Rule flag '{flag}' triggered."))[0],
            description=FLAG_DESCRIPTIONS.get(flag, ("low", f"Rule flag '{flag}' triggered."))[1],
        )
        for flag in (anomaly.flags or [])
    ]

    top_reasons = [c.reason for c in contributions if c.contribution_score > 0][:2]
    summary = " ".join(top_reasons) if top_reasons else "Flagged by Isolation Forest multivariate distribution."

    return AnomalyInsightsResponse(
        anomaly_id=anomaly.id,
        score=float(anomaly.score),
        is_anomaly=bool(anomaly.is_anomaly),
        model_version=anomaly.model_version,
        summary=summary,
        feature_contributions=contributions,
        flag_explanations=flag_explanations,
    )
