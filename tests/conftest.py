"""Shared pytest fixtures for APIGuard unit and integration tests.

Uses in-memory SQLite by default; when TEST_DATABASE_URL is set (e.g. MySQL 8 test DB),
runs the full suite against that database without modifying development data.
"""

from datetime import datetime, timezone
import os
import tempfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Integer, create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_session
from app.main import app
from app.models.test_case import GeneratedTestCase
from app.services import model_registry
from app.services.api_keys import clear_rate_limits
from app.services.auth import clear_auth_rate_limits
from app.services.features import set_scaler


def _build_test_engine():
    test_db_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if test_db_url:
        engine = create_engine(test_db_url, pool_pre_ping=True)
        with engine.begin() as conn:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            for tbl in reversed(Base.metadata.sorted_tables):
                conn.execute(text(f"DROP TABLE IF EXISTS `{tbl.name}`"))
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        Base.metadata.create_all(bind=engine)
        return engine, False, {}, None

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    orig_types = {}
    tc_idx = next(idx for idx in GeneratedTestCase.__table__.indexes if idx.name == "idx_status")
    orig_idx_name = tc_idx.name
    tc_idx.name = "idx_tc_status"

    for tbl in Base.metadata.sorted_tables:
        if "id" in tbl.c:
            orig_types[tbl.name] = tbl.c.id.type
            tbl.c.id.type = Integer()
    Base.metadata.create_all(bind=engine)
    return engine, True, orig_types, orig_idx_name


def _teardown_test_engine(engine, is_sqlite, orig_types, orig_idx_name):
    if is_sqlite:
        tc_idx = next(idx for idx in GeneratedTestCase.__table__.indexes if idx.name == "idx_tc_status")
        tc_idx.name = orig_idx_name
        for tbl in Base.metadata.sorted_tables:
            if tbl.name in orig_types:
                tbl.c.id.type = orig_types[tbl.name]
    engine.dispose()


@pytest.fixture()
def db_session():
    """Provide an isolated database session with all APIGuard tables."""
    engine, is_sqlite, orig_types, orig_idx_name = _build_test_engine()
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        _teardown_test_engine(engine, is_sqlite, orig_types, orig_idx_name)


@pytest.fixture()
def client(monkeypatch):
    """Provide a FastAPI TestClient backed by an isolated test DB and temp model dir."""
    set_scaler(None)
    clear_rate_limits()
    clear_auth_rate_limits()
    engine, is_sqlite, orig_types, orig_idx_name = _build_test_engine()

    monkeypatch.setattr("app.main.init_db_with_retry", lambda: None)
    monkeypatch.setattr("app.main.load_model", lambda: False)

    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_session():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_get_session
    with tempfile.TemporaryDirectory() as tmpdir:
        monkeypatch.setattr(settings, "MODEL_DIR", tmpdir)
        monkeypatch.setattr(settings, "JWT_SECRET_KEY", "test-only-jwt-secret-key-at-least-32-chars")
        model_registry.clear_user_registries()
        orig_registry = model_registry.registry
        temp_reg = model_registry.ModelRegistry(model_dir=tmpdir)
        model_registry.registry = temp_reg

        with TestClient(app) as test_client:
            yield test_client

        model_registry.clear_user_registries()
        model_registry.registry = orig_registry

    app.dependency_overrides.clear()
    set_scaler(None)
    clear_rate_limits()
    clear_auth_rate_limits()
    _teardown_test_engine(engine, is_sqlite, orig_types, orig_idx_name)


@pytest.fixture()
def seed_logs():
    """Return a list of synthetic normal and anomalous log payloads."""
    logs = [
        {
            "method": "GET",
            "endpoint": "/api/v1/products",
            "status_code": 200,
            "latency_ms": 100.0 + i * 5,
            "payload_size_bytes": 256,
            "request_timestamp": datetime(2025, 1, 15, 14, i % 60, tzinfo=timezone.utc).isoformat(),
        }
        for i in range(13)
    ]
    logs.extend(
        [
            {
                "method": "POST",
                "endpoint": "/api/v1/orders",
                "status_code": 500,
                "latency_ms": 12000.0,
                "payload_size_bytes": 200000,
                "request_timestamp": "2025-01-15T02:00:00Z",
                "request_headers": {"content-type": "application/json"},
                "payload_preview": '{"order_id": 99}',
            },
            {
                "method": "GET",
                "endpoint": "/api/v1/admin/export",
                "status_code": 403,
                "latency_ms": 250.0,
                "payload_size_bytes": 2048,
                "request_timestamp": "2025-01-15T01:00:00Z",
            },
        ]
    )
    return logs


@pytest.fixture()
def auth_client(client):
    """Provide an authenticated TestClient signed up and logged in as a test user."""
    client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Test User",
            "email": "testuser@example.com",
            "password": "StrongPassword123!",
        },
    )
    res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "testuser@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 200
    return client
