"""Unit tests for Phase 3 model registry."""

from datetime import datetime, timezone
from pathlib import Path
import tempfile

import joblib
import pytest

from app.models.api_log import ApiLog
from app.services.features import get_scaler, set_scaler
from app.services.model_registry import ModelRegistry


def _seed_db_logs(db_session, count: int = 20):
    for i in range(count):
        is_anom = (i == count - 1)
        db_session.add(
            ApiLog(
                method="POST" if is_anom else "GET",
                endpoint="/api/v1/orders" if is_anom else "/api/v1/products",
                status_code=500 if is_anom else 200,
                latency_ms=8000.0 if is_anom else 100.0 + i,
                payload_size_bytes=200000 if is_anom else 256,
                request_hour=2 if is_anom else 14,
                request_timestamp=datetime(2025, 1, 15, 2 if is_anom else 14, i % 60, tzinfo=timezone.utc),
            )
        )
    db_session.commit()


def test_missing_artifacts_and_validation_errors(db_session):
    with tempfile.TemporaryDirectory() as tmpdir:
        reg = ModelRegistry(model_dir=tmpdir)
        assert reg.load() is False
        assert reg.get_status()["loaded"] is False

        with pytest.raises(ValueError, match="Insufficient training data"):
            reg.train(db_session, window_size=100, contamination=0.05)

        with pytest.raises(ValueError, match="window_size"):
            reg.train(db_session, window_size=0, contamination=0.05)

        with pytest.raises(ValueError, match="contamination"):
            reg.train(db_session, window_size=100, contamination=0.9)


def test_train_persist_load_retrain_and_rollback_safety(db_session):
    _seed_db_logs(db_session, count=20)
    with tempfile.TemporaryDirectory() as tmpdir:
        reg = ModelRegistry(model_dir=tmpdir)
        res1 = reg.train(db_session, window_size=100, contamination=0.05)

        assert reg.is_loaded() is True
        assert res1["trained_on"] == 20
        for fname in ("model.joblib", "scaler.joblib", "metadata.joblib"):
            assert (Path(tmpdir) / fname).exists()

        meta1 = joblib.load(Path(tmpdir) / "metadata.joblib")
        for key in ("model_version", "trained_at", "trained_on", "contamination", "n_estimators", "threshold", "score_min", "score_max"):
            assert key in meta1

        # Fresh registry loads persisted artifacts and injects scaler
        set_scaler(None)
        reg2 = ModelRegistry(model_dir=tmpdir)
        assert reg2.load() is True
        assert reg2.get_status()["model_version"] == res1["model_version"]
        assert get_scaler() is not None

        # Retraining produces a new unique version
        res2 = reg2.train(db_session, window_size=100, contamination=0.1)
        assert res2["model_version"] != res1["model_version"]

        # Failed training preserves previous working model & artifacts
        db_session.query(ApiLog).delete()
        db_session.commit()
        with pytest.raises(ValueError):
            reg2.train(db_session, window_size=100, contamination=0.05)

        assert reg2.is_loaded() is True
        assert reg2.get_status()["model_version"] == res2["model_version"]
        assert joblib.load(Path(tmpdir) / "metadata.joblib")["model_version"] == res2["model_version"]
