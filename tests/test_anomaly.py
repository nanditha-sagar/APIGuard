"""Focused tests for Phase 4 anomaly detection service."""

from datetime import datetime, timezone
import tempfile

import pytest
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import sessionmaker

from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.endpoint import Endpoint
from app.services.anomaly import compute_flags, score_log
from app.services.features import get_scaler, set_scaler
from app.services.model_registry import ModelRegistry


@pytest.fixture()
def db_session():
    """Create an in-memory SQLite DB for api_logs, endpoints, and anomaly_scores."""
    engine = create_engine("sqlite:///:memory:")
    tables = [ApiLog.__table__, Endpoint.__table__, AnomalyScore.__table__]

    # SQLite only auto-increments INTEGER PRIMARY KEY, not BIGINT
    orig_types = {}
    for tbl in tables:
        orig_types[tbl.name] = tbl.c.id.type
        tbl.c.id.type = Integer()
        tbl.create(bind=engine)

    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        for tbl in tables:
            tbl.c.id.type = orig_types[tbl.name]


def _make_endpoint(
    path: str = "/api/v1/products",
    method: str = "GET",
    avg_latency_ms: float = 150.0,
    request_count: int = 100,
    error_rate: float = 0.01,
) -> Endpoint:
    now = datetime(2025, 1, 15, 14, 0, tzinfo=timezone.utc)
    return Endpoint(
        path=path,
        method=method,
        first_seen=now,
        last_seen=now,
        request_count=request_count,
        avg_latency_ms=avg_latency_ms,
        error_rate=error_rate,
        is_active=True,
    )


def test_normal_request_has_no_flags():
    ep = _make_endpoint()
    gl = {"p95_latency_ms": 400.0, "p95_payload_bytes": 2048.0}
    log = {
        "method": "GET",
        "endpoint": "/api/v1/products",
        "status_code": 200,
        "latency_ms": 120.0,
        "payload_size_bytes": 256,
        "request_hour": 14,
    }
    assert compute_flags(log, ep, gl) == []


def test_individual_rule_triggers():
    ep = _make_endpoint(avg_latency_ms=150.0, request_count=100, error_rate=0.01)
    gl = {"p95_latency_ms": 5000.0, "p95_payload_bytes": 200000.0}
    base = {
        "method": "POST",
        "endpoint": "/api/v1/products",
        "status_code": 200,
        "latency_ms": 150.0,
        "payload_size_bytes": 256,
        "request_hour": 14,
    }

    assert "high_latency" in compute_flags({**base, "latency_ms": 1200.0}, ep, gl)
    assert "extreme_latency" in compute_flags({**base, "latency_ms": 12000.0}, ep, gl)
    assert "5xx_status" in compute_flags({**base, "status_code": 503}, ep, gl)
    assert "4xx_status" in compute_flags({**base, "status_code": 404}, ep, gl)
    assert "unusual_hour" in compute_flags({**base, "request_hour": 2}, ep, gl)
    assert "unusual_hour" in compute_flags({**base, "request_hour": 23}, ep, gl)
    assert "large_payload" in compute_flags({**base, "payload_size_bytes": 150000}, ep, gl)
    assert "rare_endpoint" in compute_flags(base, _make_endpoint(request_count=3), gl)
    assert "method_mismatch" in compute_flags({**base, "method": "GET", "payload_size_bytes": 2048}, ep, gl)
    assert "high_error_rate_endpoint" in compute_flags(base, _make_endpoint(error_rate=0.35), gl)
    assert "latency_spike" in compute_flags({**base, "latency_ms": 6000.0}, ep, {"p95_latency_ms": 5000.0, "p95_payload_bytes": 200000.0})
    assert "payload_spike" in compute_flags({**base, "payload_size_bytes": 250000}, ep, {"p95_latency_ms": 5000.0, "p95_payload_bytes": 200000.0})


def test_cold_start_missing_artifacts_and_unseen_endpoint(db_session):
    set_scaler(None)
    with tempfile.TemporaryDirectory() as tmpdir:
        reg = ModelRegistry(model_dir=tmpdir)

        # Normal log on a known endpoint -> not anomalous, score 0.0
        ep = _make_endpoint()
        db_session.add(ep)
        normal_log = ApiLog(
            method="GET",
            endpoint="/api/v1/products",
            status_code=200,
            latency_ms=100.0,
            payload_size_bytes=128,
            request_hour=14,
            request_timestamp=datetime(2025, 1, 15, 14, 0, tzinfo=timezone.utc),
        )
        db_session.add(normal_log)
        db_session.commit()

        res_normal = score_log(db_session, normal_log, endpoint=ep, model_registry=reg, auto_load=False)
        assert res_normal.is_anomaly is False
        assert res_normal.score == 0.0
        assert res_normal.flags == []
        assert res_normal.model_version is None

        # Unseen endpoint with 5xx + unusual hour -> multiple flags -> anomaly
        anom_log = ApiLog(
            method="POST",
            endpoint="/api/v1/admin/export",
            status_code=500,
            latency_ms=12000.0,
            payload_size_bytes=512,
            request_hour=3,
            request_timestamp=datetime(2025, 1, 15, 3, 0, tzinfo=timezone.utc),
        )
        db_session.add(anom_log)
        db_session.commit()

        res_anom = score_log(db_session, anom_log, model_registry=reg, auto_load=False)
        assert res_anom.is_anomaly is True
        assert set(["5xx_status", "extreme_latency", "unusual_hour", "rare_endpoint"]).issubset(set(res_anom.flags))
        assert res_anom.score == pytest.approx(min(1.0, len(res_anom.flags) / 5.0))


def test_trained_model_scoring_and_no_duplicate_persistence(db_session):
    ep = _make_endpoint(avg_latency_ms=120.0, request_count=100, error_rate=0.0)
    db_session.add(ep)

    for i in range(25):
        is_bad = (i == 24)
        db_session.add(
            ApiLog(
                method="POST" if is_bad else "GET",
                endpoint="/api/v1/orders" if is_bad else "/api/v1/products",
                status_code=500 if is_bad else 200,
                latency_ms=9000.0 if is_bad else 110.0 + i,
                payload_size_bytes=220000 if is_bad else 256,
                request_hour=2 if is_bad else 14,
                request_timestamp=datetime(2025, 1, 15, 2 if is_bad else 14, i % 60, tzinfo=timezone.utc),
            )
        )
    db_session.commit()

    with tempfile.TemporaryDirectory() as tmpdir:
        reg = ModelRegistry(model_dir=tmpdir)
        reg.train(db_session, window_size=100, contamination=0.05)
        scaler_mean_before = get_scaler().mean_.copy()

        # Score normal log
        normal_log = db_session.query(ApiLog).filter(ApiLog.status_code == 200).first()
        res1 = score_log(db_session, normal_log, endpoint=ep, model_registry=reg)
        assert 0.0 <= res1.score <= 1.0
        assert res1.model_version == reg.get_status()["model_version"]
        assert res1.is_anomaly is False

        # Re-scoring same log updates rather than duplicating AnomalyScore
        res1_again = score_log(db_session, normal_log, endpoint=ep, model_registry=reg)
        assert res1_again.id == res1.id
        assert db_session.query(AnomalyScore).filter(AnomalyScore.log_id == normal_log.id).count() == 1

        # Score anomalous log
        bad_log = db_session.query(ApiLog).filter(ApiLog.status_code == 500).first()
        res_bad = score_log(db_session, bad_log, model_registry=reg)
        assert 0.0 <= res_bad.score <= 1.0
        assert res_bad.is_anomaly is True
        assert res_bad.score >= res1.score

        # Scaler was never refitted during inference
        assert (get_scaler().mean_ == scaler_mean_before).all()
