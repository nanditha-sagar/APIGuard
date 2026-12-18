"""Database constraints, JSON columns, cascading deletes, and MySQL upgrade migration tests."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.models.anomaly_score import AnomalyScore
from app.models.api_key import ApiKey
from app.models.api_log import ApiLog
from app.models.endpoint import Endpoint
from app.models.notification import Notification
from app.models.test_case import GeneratedTestCase
from app.models.user import AppUser
from app.models.user_preference import UserPreference


def test_constraints_json_columns_and_cascading_deletes(db_session):
    if db_session.bind.dialect.name == "sqlite":
        db_session.execute(text("PRAGMA foreign_keys = ON"))

    user = AppUser(
        full_name="Constraint User",
        email="constraint@example.com",
        password_hash="hashed",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Duplicate email violates unique constraint
    dup_user = AppUser(
        full_name="Dup",
        email="constraint@example.com",
        password_hash="hashed",
        is_active=True,
    )
    db_session.add(dup_user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    now = datetime(2025, 1, 15, 14, 0, tzinfo=timezone.utc)
    log = ApiLog(
        user_id=user.id,
        method="POST",
        endpoint="/api/v1/orders",
        status_code=500,
        latency_ms=4200.0,
        payload_size_bytes=256,
        request_hour=14,
        request_timestamp=now,
        request_headers={"content-type": "application/json"},
    )
    ep = Endpoint(
        user_id=user.id,
        path="/api/v1/orders",
        method="POST",
        first_seen=now,
        last_seen=now,
        request_count=1,
        avg_latency_ms=4200.0,
        error_rate=1.0,
        is_active=True,
    )
    pref = UserPreference(user_id=user.id, preferences={"theme": "dark"})
    key = ApiKey(
        user_id=user.id,
        name="MySQL Test Key",
        key_prefix="apg_12345678",
        key_hash="a" * 64,
        is_active=True,
    )
    db_session.add_all([log, ep, pref, key])
    db_session.commit()
    db_session.refresh(log)

    anom = AnomalyScore(
        user_id=user.id,
        log_id=log.id,
        score=0.95,
        is_anomaly=True,
        flags=["5xx_status", "high_latency"],
        model_version="iforest_v1",
    )
    db_session.add(anom)
    db_session.commit()
    db_session.refresh(anom)

    tc = GeneratedTestCase(
        user_id=user.id,
        anomaly_id=anom.id,
        title="5xx regression test",
        test_type="negative",
        suggested_request={"method": "POST", "endpoint": "/api/v1/orders"},
        priority="high",
        status="suggested",
    )
    notif = Notification(
        user_id=user.id,
        anomaly_id=anom.id,
        category="Server Errors",
        title="Server Errors: POST /api/v1/orders",
        message="500 error",
        is_read=False,
    )
    db_session.add_all([tc, notif])
    db_session.commit()

    # Verify JSON round-trip
    assert db_session.query(ApiLog).filter(ApiLog.id == log.id).first().request_headers == {
        "content-type": "application/json"
    }
    assert db_session.query(AnomalyScore).filter(AnomalyScore.id == anom.id).first().flags == [
        "5xx_status",
        "high_latency",
    ]

    # Deleting user cascades to all child records
    db_session.delete(user)
    db_session.commit()

    assert db_session.query(ApiLog).count() == 0
    assert db_session.query(Endpoint).count() == 0
    assert db_session.query(AnomalyScore).count() == 0
    assert db_session.query(GeneratedTestCase).count() == 0
    assert db_session.query(ApiKey).count() == 0
    assert db_session.query(Notification).count() == 0
    assert db_session.query(UserPreference).count() == 0


def test_mysql_upgrade_migration_preserves_legacy_data(db_session, monkeypatch):
    """When running on MySQL, verify run_schema_migrations upgrades legacy tables without data loss."""
    engine = db_session.bind
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL-specific DDL migration test")

    import app.main as main_mod

    monkeypatch.setattr(main_mod, "engine", engine)

    # Simulate legacy schema (pre-multi-user) with existing log row
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for tbl in ["notifications", "generated_test_cases", "anomaly_scores", "endpoints", "api_logs"]:
            conn.execute(text(f"DROP TABLE IF EXISTS `{tbl}`"))
        conn.execute(
            text(
                """
                CREATE TABLE api_logs (
                  id BIGINT AUTO_INCREMENT PRIMARY KEY,
                  method VARCHAR(10) NOT NULL,
                  endpoint VARCHAR(255) NOT NULL,
                  status_code SMALLINT NOT NULL,
                  latency_ms FLOAT NOT NULL,
                  payload_size_bytes INT DEFAULT 0 NOT NULL,
                  request_hour TINYINT NOT NULL,
                  request_timestamp DATETIME(6) NOT NULL,
                  ip_address VARCHAR(64),
                  user_id VARCHAR(64),
                  request_headers JSON,
                  payload_preview TEXT,
                  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE endpoints (
                  id BIGINT AUTO_INCREMENT PRIMARY KEY,
                  path VARCHAR(255) NOT NULL,
                  method VARCHAR(10) NOT NULL,
                  first_seen DATETIME(6) NOT NULL,
                  last_seen DATETIME(6) NOT NULL,
                  request_count BIGINT DEFAULT 0 NOT NULL,
                  avg_latency_ms FLOAT DEFAULT 0 NOT NULL,
                  error_rate FLOAT DEFAULT 0 NOT NULL,
                  is_active BOOLEAN DEFAULT TRUE NOT NULL,
                  UNIQUE KEY uq_endpoint_method (path, method)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO api_logs (method, endpoint, status_code, latency_ms, request_hour, request_timestamp)
                VALUES ('GET', '/legacy', 200, 50.0, 12, '2025-01-15 12:00:00')
                """
            )
        )
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))

    main_mod.run_schema_migrations()

    inspector = inspect(engine)
    ep_idxs = {i["name"] for i in inspector.get_indexes("endpoints")}
    assert "uq_user_endpoint_method" in ep_idxs
    assert "uq_endpoint_method" not in ep_idxs

    api_cols = {c["name"]: str(c["type"]).upper() for c in inspector.get_columns("api_logs")}
    assert "BIGINT" in api_cols["user_id"]

    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM api_logs WHERE endpoint = '/legacy'")).scalar()
        assert count == 1
