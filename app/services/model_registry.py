"""Model registry for APIGuard Isolation Forest training, persistence, and auto-training."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import threading
from typing import Any, Callable, Dict, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import SessionLocal
from app.models.api_log import ApiLog
from app.services.features import (
    FEATURE_NAMES,
    build_feature_frame,
    compute_endpoint_stats,
    compute_global_stats,
    get_scaler,
    set_scaler,
)

logger = logging.getLogger(__name__)

MIN_TRAINING_LOGS = 10

MODEL_FILENAME = "model.joblib"
SCALER_FILENAME = "scaler.joblib"
METADATA_FILENAME = "metadata.joblib"

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="apiguard-train")


class ModelRegistry:
    """Manages lifecycle of a user's IsolationForest model, scaler, and training state."""

    def __init__(self, model_dir: Optional[str] = None) -> None:
        self._model_dir = Path(model_dir or settings.MODEL_DIR)
        self._model: Optional[IsolationForest] = None
        self._scaler: Optional[StandardScaler] = None
        self._metadata: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._training_status: str = "idle"  # idle | training | failed
        self._last_error: Optional[str] = None

    @property
    def model_dir(self) -> Path:
        return self._model_dir

    def is_loaded(self) -> bool:
        return self._model is not None and self._scaler is not None

    def get_model(self) -> Optional[IsolationForest]:
        return self._model

    def get_scaler(self) -> Optional[StandardScaler]:
        return self._scaler

    def get_metadata(self) -> Dict[str, Any]:
        return dict(self._metadata)

    def get_training_status(self) -> str:
        with self._lock:
            return self._training_status

    def try_begin_training(self) -> bool:
        """Atomically mark this registry as training; returns False if already training."""
        with self._lock:
            if self._training_status == "training":
                return False
            self._training_status = "training"
            self._last_error = None
            return True

    def finish_training(self, error: Optional[str] = None) -> None:
        """Mark training complete or failed."""
        with self._lock:
            if error is not None:
                self._training_status = "failed"
                self._last_error = error
            else:
                self._training_status = "idle"
                self._last_error = None

    def get_status(self, eligible_logs: int = 0) -> Dict[str, Any]:
        """Return current model status and auto-training progress."""
        with self._lock:
            training_status = self._training_status
            last_error = self._last_error

        loaded = self.is_loaded()
        trained_on = self._metadata.get("trained_on")
        last_total = int(self._metadata.get("total_logs_at_train", trained_on or 0))
        if not loaded:
            next_train_at = settings.AUTO_TRAIN_MIN_LOGS
            progress = min(100.0, round((eligible_logs / max(1, next_train_at)) * 100.0, 1))
        else:
            next_train_at = last_total + settings.AUTO_RETRAIN_INTERVAL
            since_last = max(0, eligible_logs - last_total)
            progress = min(100.0, round((since_last / max(1, settings.AUTO_RETRAIN_INTERVAL)) * 100.0, 1))

        return {
            "loaded": loaded,
            "model_version": self._metadata.get("model_version"),
            "trained_at": self._metadata.get("trained_at"),
            "n_estimators": self._metadata.get("n_estimators"),
            "contamination": self._metadata.get("contamination"),
            "training_status": training_status,
            "last_error": last_error,
            "trained_on": trained_on,
            "eligible_logs": eligible_logs,
            "next_train_at": next_train_at,
            "progress_percent": progress,
        }

    def normalize_score(self, raw_score: float) -> float:
        """Normalize raw -decision_function score to [0.0, 1.0] using training bounds."""
        score_min = float(self._metadata.get("score_min", 0.0))
        score_max = float(self._metadata.get("score_max", 1.0))
        if score_max <= score_min:
            return 0.0
        norm = (raw_score - score_min) / (score_max - score_min)
        return float(np.clip(norm, 0.0, 1.0))

    def load(self, model_dir: Optional[str] = None) -> bool:
        """Load persisted model, scaler, and metadata if present."""
        target_dir = Path(model_dir) if model_dir else self._model_dir
        model_path = target_dir / MODEL_FILENAME
        scaler_path = target_dir / SCALER_FILENAME
        metadata_path = target_dir / METADATA_FILENAME

        if not (model_path.exists() and scaler_path.exists() and metadata_path.exists()):
            return False

        loaded_model = joblib.load(model_path)
        loaded_scaler = joblib.load(scaler_path)
        loaded_metadata = joblib.load(metadata_path)

        self._model_dir = target_dir
        self._model = loaded_model
        self._scaler = loaded_scaler
        self._metadata = dict(loaded_metadata) if isinstance(loaded_metadata, dict) else {}
        set_scaler(loaded_scaler)
        return True

    def _save_artifacts(
        self,
        model: IsolationForest,
        scaler: StandardScaler,
        metadata: Dict[str, Any],
    ) -> None:
        """Persist artifacts atomically so failed writes cannot corrupt existing files."""
        self._model_dir.mkdir(parents=True, exist_ok=True)
        pairs = [
            (model, self._model_dir / MODEL_FILENAME),
            (scaler, self._model_dir / SCALER_FILENAME),
            (metadata, self._model_dir / METADATA_FILENAME),
        ]
        tmp_paths = []
        try:
            for obj, target in pairs:
                tmp = target.with_suffix(".joblib.tmp")
                joblib.dump(obj, tmp)
                tmp_paths.append((tmp, target))

            for tmp, target in tmp_paths:
                os.replace(tmp, target)
        except Exception:
            for tmp, _ in tmp_paths:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
            raise

    def train(
        self,
        session: Session,
        window_size: int = 10000,
        contamination: float = 0.05,
        n_estimators: Optional[int] = None,
        user_id: Optional[int] = None,
        total_logs_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Train IsolationForest on the latest `window_size` logs (scoped to user_id if given)."""
        if window_size < 1:
            raise ValueError("window_size must be at least 1.")
        if not (0.0 < contamination <= 0.5):
            raise ValueError("contamination must be in the range (0.0, 0.5].")

        estimators = n_estimators if n_estimators is not None else settings.MODEL_N_ESTIMATORS
        if estimators < 1:
            raise ValueError("n_estimators must be at least 1.")

        query = session.query(ApiLog)
        if user_id is not None:
            query = query.filter(ApiLog.user_id == user_id)

        if total_logs_count is None:
            count_q = session.query(func.count(ApiLog.id))
            if user_id is not None:
                count_q = count_q.filter(ApiLog.user_id == user_id)
            total_logs_count = int(count_q.scalar() or 0)

        rows = (
            query.order_by(ApiLog.request_timestamp.desc(), ApiLog.id.desc())
            .limit(window_size)
            .all()
        )
        if len(rows) < MIN_TRAINING_LOGS:
            raise ValueError(
                f"Insufficient training data: need at least {MIN_TRAINING_LOGS} logs, found {len(rows)}."
            )

        records = [
            {
                "method": r.method,
                "endpoint": r.endpoint,
                "status_code": r.status_code,
                "latency_ms": r.latency_ms,
                "payload_size_bytes": r.payload_size_bytes,
                "request_timestamp": r.request_timestamp,
            }
            for r in rows
        ]
        df = pd.DataFrame(records)

        prev_scaler = get_scaler()
        try:
            endpoint_stats = compute_endpoint_stats(df)
            global_stats = compute_global_stats(df)
            feature_df = build_feature_frame(
                df,
                fit_scaler=True,
                endpoint_stats=endpoint_stats,
                global_stats=global_stats,
            )
            scaler = get_scaler()
            if scaler is None:
                raise RuntimeError("Feature pipeline did not produce a fitted StandardScaler.")

            X = feature_df[FEATURE_NAMES].values.astype(float)
            model = IsolationForest(
                n_estimators=estimators,
                contamination=contamination,
                random_state=42,
            )
            model.fit(X)

            raw_scores = -model.decision_function(X)
            threshold = float(np.percentile(raw_scores, (1.0 - contamination) * 100.0))
            score_min = float(np.min(raw_scores))
            score_max = float(np.max(raw_scores))
            anomaly_ratio = float(np.mean(raw_scores > threshold))

            trained_at_dt = datetime.now(timezone.utc)
            model_version = f"iforest_v1_{trained_at_dt.strftime('%Y%m%dT%H%M%SZ')}"
            if model_version == self._metadata.get("model_version"):
                model_version = f"iforest_v1_{trained_at_dt.strftime('%Y%m%dT%H%M%S%fZ')}"

            metadata: Dict[str, Any] = {
                "model_version": model_version,
                "user_id": user_id,
                "trained_at": trained_at_dt.isoformat(),
                "trained_on": int(len(df)),
                "total_logs_at_train": int(total_logs_count),
                "contamination": float(contamination),
                "n_estimators": int(estimators),
                "threshold": threshold,
                "score_min": score_min,
                "score_max": score_max,
                "anomaly_ratio": anomaly_ratio,
                "feature_names": list(FEATURE_NAMES),
                "endpoint_stats": endpoint_stats,
                "global_stats": global_stats,
            }

            self._save_artifacts(model, scaler, metadata)
        except Exception:
            set_scaler(prev_scaler)
            raise

        self._model = model
        self._scaler = scaler
        self._metadata = metadata
        return {
            "model_version": metadata["model_version"],
            "trained_on": metadata["trained_on"],
            "anomaly_ratio": metadata["anomaly_ratio"],
            "trained_at": metadata["trained_at"],
        }


# Shared default registry (CLI/legacy) and per-user isolated registries
registry = ModelRegistry()
_user_registries: Dict[int, ModelRegistry] = {}
_registries_lock = threading.Lock()


def get_user_registry(user_id: Optional[int] = None) -> ModelRegistry:
    """Return an isolated ModelRegistry for the given user_id (or default if None)."""
    if user_id is None:
        return registry
    with _registries_lock:
        reg = _user_registries.get(user_id)
        if reg is None:
            user_dir = str(Path(settings.MODEL_DIR) / f"user_{user_id}")
            reg = ModelRegistry(model_dir=user_dir)
            reg.load()
            _user_registries[user_id] = reg
        return reg


def clear_user_registries() -> None:
    """Clear in-memory per-user registry cache (used in tests)."""
    with _registries_lock:
        _user_registries.clear()


def any_model_loaded() -> bool:
    """Return True if the default registry or any user registry has a loaded model."""
    with _registries_lock:
        regs = list(_user_registries.values())
    return registry.is_loaded() or any(r.is_loaded() for r in regs)


def train_model(
    session: Session,
    window_size: int = 10000,
    contamination: float = 0.05,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Train the user-scoped (or default) model registry and persist artifacts."""
    target = get_user_registry(user_id)
    if not target.try_begin_training():
        raise RuntimeError("A training job is already in progress for this user.")
    try:
        result = target.train(
            session=session,
            window_size=window_size,
            contamination=contamination,
            user_id=user_id,
        )
        target.finish_training()
        return result
    except Exception as exc:
        target.finish_training(error=str(exc))
        raise


def _run_background_training(
    user_id: int,
    reg: ModelRegistry,
    total_logs_count: int,
    session_factory: Callable[[], Session],
) -> None:
    """Background worker task that trains a user's IsolationForest model."""
    session = session_factory()
    try:
        reg.train(
            session=session,
            window_size=settings.MODEL_TRAIN_WINDOW,
            contamination=settings.MODEL_CONTAMINATION,
            user_id=user_id,
            total_logs_count=total_logs_count,
        )
        reg.finish_training()
    except Exception as exc:
        logger.exception("Auto-training failed for user %s: %s", user_id, exc)
        reg.finish_training(error=str(exc))
    finally:
        session.close()


def trigger_auto_train_if_needed(
    session: Session,
    user_id: Optional[int],
    session_factory: Optional[Callable[[], Session]] = None,
) -> bool:
    """Check if user reached initial or retrain threshold and schedule background training.

    Returns True if a background training job was scheduled, False otherwise.
    """
    if not settings.AUTO_TRAIN_ENABLED or user_id is None:
        return False

    reg = get_user_registry(user_id)
    if reg.get_training_status() == "training":
        return False

    eligible_count = int(
        session.query(func.count(ApiLog.id))
        .filter(ApiLog.user_id == user_id)
        .scalar()
        or 0
    )

    should_train = False
    if not reg.is_loaded():
        if eligible_count >= settings.AUTO_TRAIN_MIN_LOGS:
            should_train = True
    else:
        last_total = int(
            reg.get_metadata().get(
                "total_logs_at_train",
                reg.get_metadata().get("trained_on", 0),
            )
        )
        if (eligible_count - last_total) >= settings.AUTO_RETRAIN_INTERVAL:
            should_train = True

    if not should_train:
        return False

    if not reg.try_begin_training():
        return False

    factory = session_factory or sessionmaker(
        bind=session.get_bind(),
        autoflush=False,
        autocommit=False,
    )
    _executor.submit(_run_background_training, user_id, reg, eligible_count, factory)
    return True


def load_model(model_dir: Optional[str] = None, user_id: Optional[int] = None) -> bool:
    """Load saved artifacts into the user-scoped (or default) model registry."""
    target = get_user_registry(user_id)
    return target.load(model_dir=model_dir)


def get_model_status(
    user_id: Optional[int] = None,
    session: Optional[Session] = None,
) -> Dict[str, Any]:
    """Return current status of the user-scoped (or default) model registry."""
    target = get_user_registry(user_id)
    eligible_logs = 0
    if session is not None and user_id is not None:
        eligible_logs = int(
            session.query(func.count(ApiLog.id))
            .filter(ApiLog.user_id == user_id)
            .scalar()
            or 0
        )
    return target.get_status(eligible_logs=eligible_logs)
