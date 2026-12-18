"""Focused tests for Phase 5 test case generation service."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import sessionmaker

from app.models.anomaly_score import AnomalyScore
from app.models.api_log import ApiLog
from app.models.test_case import GeneratedTestCase
from app.services.test_generator import (
    create_test_case_for_anomaly,
    create_test_cases_for_anomaly,
    generate_test_case,
    generate_test_cases_for_anomaly,
    select_primary_flag,
)


@pytest.fixture()
def db_session():
    """Create an in-memory SQLite DB for api_logs, anomaly_scores, and generated_test_cases."""
    engine = create_engine("sqlite:///:memory:")
    tables = [ApiLog.__table__, AnomalyScore.__table__, GeneratedTestCase.__table__]

    orig_types = {}
    tc_idx = next(idx for idx in GeneratedTestCase.__table__.indexes if idx.name == "idx_status")
    orig_idx_name = tc_idx.name
    tc_idx.name = "idx_tc_status"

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
        tc_idx.name = orig_idx_name
        for tbl in tables:
            tbl.c.id.type = orig_types[tbl.name]


def _make_anomaly(
    anomaly_id: int = 1,
    flags=None,
    method: str = "POST",
    endpoint: str = "/api/v1/users",
    headers=None,
    payload_preview: str = '{"email":"a@b.com"}',
    include_log: bool = True,
) -> AnomalyScore:
    log = None
    if include_log:
        log = ApiLog(
            id=10,
            method=method,
            endpoint=endpoint,
            status_code=500,
            latency_ms=4820.5,
            payload_size_bytes=128,
            request_hour=3,
            request_timestamp=datetime(2025, 1, 15, 3, 14, tzinfo=timezone.utc),
            request_headers=headers,
            payload_preview=payload_preview,
        )
    return AnomalyScore(
        id=anomaly_id,
        log_id=10,
        score=0.91,
        is_anomaly=True,
        flags=flags if flags is not None else [],
        model_version="iforest_v1",
        log=log,
    )


@pytest.mark.parametrize(
    "flag,expected_type,expected_priority",
    [
        ("high_latency", "load", "high"),
        ("extreme_latency", "load", "high"),
        ("5xx_status", "negative", "high"),
        ("4xx_status", "negative", "medium"),
        ("large_payload", "boundary", "medium"),
        ("unusual_hour", "security", "low"),
        ("rare_endpoint", "smoke", "low"),
        ("method_mismatch", "boundary", "low"),
        ("high_error_rate_endpoint", "load", "low"),
    ],
)
def test_flag_mapping_type_and_priority(flag, expected_type, expected_priority):
    anomaly = _make_anomaly(flags=[flag])
    case = generate_test_case(anomaly)
    assert case["test_type"] == expected_type
    assert case["priority"] == expected_priority
    req = case["suggested_request"]
    for key in ("method", "endpoint", "headers", "body", "expected_status", "assertions"):
        assert key in req


def test_primary_flag_selection_and_multiple_cases():
    flags = ["rare_endpoint", "unusual_hour", "4xx_status", "5xx_status"]
    assert select_primary_flag(flags) == "5xx_status"

    anomaly = _make_anomaly(flags=["high_latency", "extreme_latency", "5xx_status", "unusual_hour"])
    primary = generate_test_case(anomaly)
    assert primary["test_type"] == "negative"
    assert primary["priority"] == "high"

    # Secondary generation deduplicates high_latency + extreme_latency into one load test
    multi = generate_test_cases_for_anomaly(anomaly, include_secondary=True)
    assert len(multi) == 3
    assert [c["test_type"] for c in multi] == ["negative", "load", "security"]


def test_missing_log_fields_and_sensitive_headers_stripped():
    # Missing log completely
    anomaly_no_log = _make_anomaly(flags=["rare_endpoint"], include_log=False)
    case_no_log = generate_test_case(anomaly_no_log)
    assert case_no_log["suggested_request"]["method"] == "GET"
    assert case_no_log["suggested_request"]["endpoint"] == "/unknown"
    assert case_no_log["suggested_request"]["headers"] == {}
    assert case_no_log["suggested_request"]["body"] is None

    # Sensitive auth headers must be stripped, non-sensitive kept
    anomaly_with_auth = _make_anomaly(
        flags=["5xx_status"],
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer secret-token",
            "X-API-Key": "secret-key",
            "Cookie": "session=abc",
        },
        payload_preview="not-json",
    )
    case_auth = generate_test_case(anomaly_with_auth)
    req_headers = case_auth["suggested_request"]["headers"]
    assert req_headers == {"Content-Type": "application/json"}
    assert case_auth["suggested_request"]["body"] == "not-json"


def test_persistence_relationship_and_duplicate_prevention(db_session):
    log = ApiLog(
        method="POST",
        endpoint="/api/v1/orders",
        status_code=500,
        latency_ms=5200.0,
        payload_size_bytes=512,
        request_hour=14,
        request_timestamp=datetime(2025, 1, 15, 14, 0, tzinfo=timezone.utc),
        request_headers={"content-type": "application/json"},
        payload_preview='{"item":"book"}',
    )
    db_session.add(log)
    db_session.flush()

    anomaly = AnomalyScore(
        log_id=log.id,
        score=0.95,
        is_anomaly=True,
        flags=["5xx_status", "high_latency"],
        model_version="iforest_v1",
    )
    db_session.add(anomaly)
    db_session.commit()
    db_session.refresh(anomaly)

    tc1 = create_test_case_for_anomaly(db_session, anomaly)
    assert tc1.id is not None
    assert tc1.anomaly_id == anomaly.id
    assert tc1.test_type == "negative"
    assert tc1.priority == "high"
    assert tc1.status == "suggested"
    assert anomaly.test_cases[0].id == tc1.id

    # Calling again must NOT create a duplicate
    tc2 = create_test_case_for_anomaly(db_session, anomaly)
    assert tc2.id == tc1.id
    assert db_session.query(GeneratedTestCase).filter(GeneratedTestCase.anomaly_id == anomaly.id).count() == 1
    assert len(create_test_cases_for_anomaly(db_session, anomaly, include_secondary=True)) == 1
