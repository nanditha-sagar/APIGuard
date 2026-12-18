"""Feature engineering for APIGuard.

Implements ``build_feature_frame(df) -> pd.DataFrame`` and
``build_feature_vector(log, endpoint_stats, global_stats) -> np.ndarray``
producing the 17 feature columns defined in README Section 7.
"""

import math
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

# Columns required in the input DataFrame
REQUIRED_COLUMNS = [
    "method",
    "endpoint",
    "status_code",
    "latency_ms",
    "payload_size_bytes",
    "request_timestamp",
]

# Raw numeric columns that get standard-scaled
RAW_NUMERIC_COLS = ["latency_ms", "payload_size_bytes", "status_code"]

# One-hot encoded HTTP methods
METHOD_ONEHOT = ["GET", "POST", "PUT", "PATCH", "DELETE"]

# Epsilon to prevent division by zero in endpoint-relative ratios
EPSILON = 1e-6

# Final feature columns (17 total)
FEATURE_NAMES = [
    "latency_ms",                        # standard-scaled
    "log_latency",
    "payload_size_bytes",                # standard-scaled
    "log_payload_size",
    "status_code",                       # standard-scaled
    "is_error",
    "is_server_error",
    "method_GET",
    "method_POST",
    "method_PUT",
    "method_PATCH",
    "method_DELETE",
    "hour_sin",
    "hour_cos",
    "endpoint_freq",
    "latency_ratio_to_endpoint_avg",
    "payload_size_ratio_to_endpoint_avg",
]

# Module-level fitted scaler (set during training or injected by model_registry)
_SCALER: Optional[StandardScaler] = None


def set_scaler(scaler: Optional[StandardScaler]) -> None:
    """Inject a pre-fitted StandardScaler for inference."""
    global _SCALER
    _SCALER = scaler


def get_scaler() -> Optional[StandardScaler]:
    """Return the currently active StandardScaler, if any."""
    return _SCALER


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return v


def _to_int(value: Any, default: int = 0) -> int:
    try:
        v = float(value)
        if not math.isfinite(v):
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def _hour_of(ts: Any) -> int:
    if isinstance(ts, pd.Timestamp):
        if pd.isna(ts):
            return 0
        return int(ts.hour)
    if isinstance(ts, datetime):
        return int(ts.hour)
    if isinstance(ts, str):
        ts_clean = ts.strip()
        if not ts_clean:
            return 0
        return int(datetime.fromisoformat(ts_clean.replace("Z", "+00:00")).hour)
    if ts is None or (isinstance(ts, float) and math.isnan(ts)):
        return 0
    raise ValueError(f"Cannot parse timestamp: {ts!r}")


def compute_endpoint_stats(df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
    """Compute per-endpoint average latency, payload size, count, and frequency."""
    stats: Dict[str, Dict[str, float]] = {}
    if df.empty or "endpoint" not in df.columns:
        return stats

    total_rows = len(df)
    for endpoint, sub in df.groupby("endpoint", dropna=False):
        ep_key = "" if pd.isna(endpoint) else str(endpoint)
        lat = pd.to_numeric(sub["latency_ms"], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        payload = pd.to_numeric(sub["payload_size_bytes"], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        count = int(len(sub))
        stats[ep_key] = {
            "avg_latency_ms": float(lat.mean()) if len(lat) else 0.0,
            "avg_payload_bytes": float(payload.mean()) if len(payload) else 0.0,
            "count": count,
            "freq": float(count / total_rows) if total_rows > 0 else 0.0,
        }
    return stats


def compute_global_stats(df: pd.DataFrame) -> Dict[str, float]:
    """Compute global average latency/payload, p95 values, and total count."""
    if df.empty:
        return {
            "avg_latency_ms": 0.0,
            "avg_payload_bytes": 0.0,
            "p95_latency_ms": 0.0,
            "p95_payload_bytes": 0.0,
            "total_count": 0,
        }

    lat = pd.to_numeric(df["latency_ms"], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    payload = pd.to_numeric(df["payload_size_bytes"], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    return {
        "avg_latency_ms": float(lat.mean()) if len(lat) else 0.0,
        "avg_payload_bytes": float(payload.mean()) if len(payload) else 0.0,
        "p95_latency_ms": float(lat.quantile(0.95)) if len(lat) else 0.0,
        "p95_payload_bytes": float(payload.quantile(0.95)) if len(payload) else 0.0,
        "total_count": int(len(df)),
    }


def _resolve_endpoint_stats(
    endpoint: str,
    endpoint_stats: Optional[Dict[str, Any]],
    global_stats: Optional[Dict[str, Any]],
) -> Dict[str, float]:
    """Resolve stats for an endpoint, falling back to global averages if unseen."""
    global_stats = global_stats or {}
    endpoint_stats = endpoint_stats or {}

    resolved_ep: Optional[Dict[str, Any]] = None
    if endpoint in endpoint_stats and isinstance(endpoint_stats[endpoint], dict):
        resolved_ep = endpoint_stats[endpoint]
    elif "avg_latency_ms" in endpoint_stats:
        resolved_ep = endpoint_stats

    if resolved_ep is not None:
        count = _to_float(resolved_ep.get("count", 0), 0.0)
        total_count = _to_float(global_stats.get("total_count", 0), 0.0)
        if "freq" in resolved_ep:
            freq = _to_float(resolved_ep["freq"], 0.0)
        elif total_count > 0:
            freq = count / total_count
        else:
            freq = 0.0
        return {
            "avg_latency_ms": _to_float(resolved_ep.get("avg_latency_ms"), _to_float(global_stats.get("avg_latency_ms"), 0.0)),
            "avg_payload_bytes": _to_float(resolved_ep.get("avg_payload_bytes"), _to_float(global_stats.get("avg_payload_bytes"), 0.0)),
            "count": count,
            "freq": freq,
        }

    return {
        "avg_latency_ms": _to_float(global_stats.get("avg_latency_ms"), 0.0),
        "avg_payload_bytes": _to_float(global_stats.get("avg_payload_bytes"), 0.0),
        "count": 0.0,
        "freq": 0.0,
    }


def _compute_raw_features(row: Dict[str, Any], endpoint_stats: Dict[str, float]) -> Dict[str, float]:
    """Compute the 17 raw (unscaled) feature values for a single log row."""
    raw_method = row.get("method")
    method = str(raw_method).upper().strip() if raw_method is not None else ""
    status_code = _to_float(row.get("status_code"), 0.0)
    latency_ms = max(_to_float(row.get("latency_ms"), 0.0), 0.0)
    payload_size_bytes = max(_to_float(row.get("payload_size_bytes"), 0.0), 0.0)
    hour = _to_int(row.get("request_hour"), 0) % 24

    ep_avg_latency = max(_to_float(endpoint_stats.get("avg_latency_ms"), 0.0), 0.0)
    ep_avg_payload = max(_to_float(endpoint_stats.get("avg_payload_bytes"), 0.0), 0.0)
    ep_freq = max(_to_float(endpoint_stats.get("freq"), 0.0), 0.0)

    features: Dict[str, float] = {
        "latency_ms": latency_ms,
        "log_latency": math.log1p(latency_ms),
        "payload_size_bytes": payload_size_bytes,
        "log_payload_size": math.log1p(payload_size_bytes),
        "status_code": status_code,
        "is_error": 1.0 if status_code >= 400 else 0.0,
        "is_server_error": 1.0 if status_code >= 500 else 0.0,
        "hour_sin": math.sin(2.0 * math.pi * hour / 24.0),
        "hour_cos": math.cos(2.0 * math.pi * hour / 24.0),
        "endpoint_freq": ep_freq,
        "latency_ratio_to_endpoint_avg": latency_ms / (ep_avg_latency + EPSILON),
        "payload_size_ratio_to_endpoint_avg": payload_size_bytes / (ep_avg_payload + EPSILON),
    }
    for m in METHOD_ONEHOT:
        features[f"method_{m}"] = 1.0 if method == m else 0.0
    return features


def build_raw_feature_frame(
    df: pd.DataFrame,
    endpoint_stats: Optional[Dict[str, Dict[str, float]]] = None,
    global_stats: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Build the 17-column unscaled feature DataFrame from raw log records."""
    if df.empty:
        return pd.DataFrame(columns=FEATURE_NAMES, dtype=float)

    df = df.copy()
    for col in ["status_code", "latency_ms", "payload_size_bytes"]:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = (
            pd.to_numeric(df[col], errors="coerce")
            .replace([np.inf, -np.inf], np.nan)
            .fillna(0.0)
        )

    if "method" not in df.columns:
        df["method"] = ""
    if "endpoint" not in df.columns:
        df["endpoint"] = ""
    if "request_timestamp" not in df.columns:
        df["request_timestamp"] = None

    ep_stats = endpoint_stats if endpoint_stats is not None else compute_endpoint_stats(df)
    gl_stats = global_stats if global_stats is not None else compute_global_stats(df)

    rows: List[Dict[str, float]] = []
    for _, row in df.iterrows():
        ep = "" if pd.isna(row["endpoint"]) else str(row["endpoint"])
        method = "" if pd.isna(row["method"]) else str(row["method"])
        hour = _to_int(row["request_hour"], 0) if "request_hour" in df.columns and not pd.isna(row.get("request_hour")) else _hour_of(row["request_timestamp"])
        r = {
            "method": method,
            "endpoint": ep,
            "status_code": row["status_code"],
            "latency_ms": row["latency_ms"],
            "payload_size_bytes": row["payload_size_bytes"],
            "request_hour": hour,
        }
        stats = _resolve_endpoint_stats(ep, ep_stats, gl_stats)
        rows.append(_compute_raw_features(r, stats))

    features = pd.DataFrame(rows, columns=FEATURE_NAMES, dtype=float)
    return features.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def apply_scaler(
    features: pd.DataFrame,
    scaler: Optional[StandardScaler] = None,
    fit: bool = False,
) -> pd.DataFrame:
    """Apply (and optionally fit) StandardScaler on RAW_NUMERIC_COLS without mutating input."""
    if features.empty:
        return features.copy()

    scaled_df = features.copy()
    if fit:
        active_scaler = StandardScaler()
        active_scaler.fit(scaled_df[RAW_NUMERIC_COLS].values.astype(float))
        set_scaler(active_scaler)
    else:
        active_scaler = scaler if scaler is not None else _SCALER

    if active_scaler is not None:
        scaled_block = active_scaler.transform(scaled_df[RAW_NUMERIC_COLS].values.astype(float))
        for i, col in enumerate(RAW_NUMERIC_COLS):
            scaled_df[col] = scaled_block[:, i]

    return scaled_df.replace([np.inf, -np.inf], np.nan).fillna(0.0)[FEATURE_NAMES]


def build_feature_frame(
    df: pd.DataFrame,
    scaler: Optional[StandardScaler] = None,
    fit_scaler: bool = True,
    endpoint_stats: Optional[Dict[str, Dict[str, float]]] = None,
    global_stats: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Build the 17-column feature DataFrame from a log DataFrame.

    When ``fit_scaler=True`` (training), fits a new StandardScaler on the
    numeric columns and stores it via ``set_scaler``. When ``fit_scaler=False``
    (inference), transforms using ``scaler`` or the stored scaler without refitting.
    """
    raw_frame = build_raw_feature_frame(
        df,
        endpoint_stats=endpoint_stats,
        global_stats=global_stats,
    )
    return apply_scaler(raw_frame, scaler=scaler, fit=fit_scaler)


def build_feature_vector(
    log: Dict[str, Any],
    endpoint_stats: Optional[Dict[str, Any]] = None,
    global_stats: Optional[Dict[str, Any]] = None,
    scaler: Optional[StandardScaler] = None,
) -> np.ndarray:
    """Build the 17-element feature vector for a single log entry (inference only).

    Uses ``scaler`` or the module-level stored scaler without refitting.
    """
    endpoint_stats = endpoint_stats or {}
    global_stats = global_stats or {"avg_latency_ms": 0.0, "avg_payload_bytes": 0.0}

    if "request_hour" in log and log["request_hour"] is not None:
        hour = _to_int(log["request_hour"], 0)
    elif "request_timestamp" in log and log["request_timestamp"] is not None:
        hour = _hour_of(log["request_timestamp"])
    else:
        hour = 0

    r = {
        "method": log.get("method", ""),
        "status_code": log.get("status_code", 0),
        "latency_ms": log.get("latency_ms", 0.0),
        "payload_size_bytes": log.get("payload_size_bytes", 0.0),
        "request_hour": hour,
    }
    ep = str(log.get("endpoint") or "")
    stats = _resolve_endpoint_stats(ep, endpoint_stats, global_stats)
    raw = _compute_raw_features(r, stats)

    active_scaler = scaler if scaler is not None else _SCALER
    if active_scaler is not None:
        x = np.array(
            [[
                float(raw["latency_ms"]),
                float(raw["payload_size_bytes"]),
                float(raw["status_code"]),
            ]],
            dtype=float,
        )
        scaled = active_scaler.transform(x)[0]
        raw["latency_ms"] = float(scaled[0])
        raw["payload_size_bytes"] = float(scaled[1])
        raw["status_code"] = float(scaled[2])

    vec = np.array([raw[name] for name in FEATURE_NAMES], dtype=float)
    return np.nan_to_num(vec, nan=0.0, posinf=0.0, neginf=0.0)
