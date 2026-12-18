"""Unit tests for Phase 2 feature engineering."""

import math

import numpy as np
import pandas as pd
import pytest

from app.services.features import (
    EPSILON,
    FEATURE_NAMES,
    build_feature_frame,
    build_feature_vector,
    build_raw_feature_frame,
    compute_endpoint_stats,
    compute_global_stats,
    get_scaler,
    set_scaler,
)


def test_feature_frame_17_columns_and_order():
    df = pd.DataFrame(
        [
            {
                "method": "GET",
                "endpoint": "/api/v1/users",
                "status_code": 200,
                "latency_ms": 100.0,
                "payload_size_bytes": 200,
                "request_timestamp": "2025-01-15T00:00:00Z",
            },
            {
                "method": "POST",
                "endpoint": "/api/v1/orders",
                "status_code": 500,
                "latency_ms": 5000.0,
                "payload_size_bytes": 150000,
                "request_timestamp": "2025-01-15T12:00:00Z",
            },
        ]
    )
    frame = build_feature_frame(df)
    assert frame.shape == (2, 17)
    assert list(frame.columns) == FEATURE_NAMES
    assert not frame.isna().any().any()
    assert np.isfinite(frame.values).all()


def test_cyclical_hour_encoding_and_unknown_method():
    df = pd.DataFrame(
        [
            {"method": "GET", "endpoint": "/a", "status_code": 200, "latency_ms": 10, "payload_size_bytes": 0, "request_timestamp": "2025-01-15T00:00:00Z"},
            {"method": "POST", "endpoint": "/a", "status_code": 200, "latency_ms": 10, "payload_size_bytes": 0, "request_timestamp": "2025-01-15T06:00:00Z"},
            {"method": "PUT", "endpoint": "/a", "status_code": 200, "latency_ms": 10, "payload_size_bytes": 0, "request_timestamp": "2025-01-15T12:00:00Z"},
            {"method": "OPTIONS", "endpoint": "/a", "status_code": 200, "latency_ms": 10, "payload_size_bytes": 0, "request_timestamp": "2025-01-15T18:00:00Z"},
        ]
    )
    raw = build_raw_feature_frame(df)
    assert raw.loc[0, "hour_sin"] == pytest.approx(0.0, abs=1e-9)
    assert raw.loc[0, "hour_cos"] == pytest.approx(1.0, abs=1e-9)
    assert raw.loc[1, "hour_sin"] == pytest.approx(1.0, abs=1e-9)
    assert raw.loc[1, "hour_cos"] == pytest.approx(0.0, abs=1e-9)
    assert raw.loc[2, "hour_sin"] == pytest.approx(0.0, abs=1e-9)
    assert raw.loc[2, "hour_cos"] == pytest.approx(-1.0, abs=1e-9)
    assert raw.loc[3, "hour_sin"] == pytest.approx(-1.0, abs=1e-9)
    assert raw.loc[3, "hour_cos"] == pytest.approx(0.0, abs=1e-9)

    # Unknown method OPTIONS -> all 5 method_* columns are 0.0
    method_cols = ["method_GET", "method_POST", "method_PUT", "method_PATCH", "method_DELETE"]
    assert raw.loc[3, method_cols].sum() == 0.0


def test_missing_nan_inf_and_unseen_endpoint_fallback():
    df = pd.DataFrame(
        [
            {"method": "GET", "endpoint": "/known", "status_code": 200, "latency_ms": 100.0, "payload_size_bytes": 200, "request_timestamp": "2025-01-15T10:00:00Z"},
            {"method": "GET", "endpoint": "/known", "status_code": float("nan"), "latency_ms": float("inf"), "payload_size_bytes": None, "request_timestamp": "2025-01-15T11:00:00Z"},
        ]
    )
    ep_stats = compute_endpoint_stats(df)
    gl_stats = compute_global_stats(df)

    scaled = build_feature_frame(df, endpoint_stats=ep_stats, global_stats=gl_stats)
    assert not scaled.isna().any().any()
    assert np.isfinite(scaled.values).all()

    scaler = get_scaler()
    assert scaler is not None
    mean_before = scaler.mean_.copy()

    # Unseen endpoint falls back to global averages and endpoint_freq == 0.0
    unseen_log = {
        "method": "DELETE",
        "endpoint": "/unseen",
        "status_code": 404,
        "latency_ms": 300.0,
        "payload_size_bytes": 400,
        "request_timestamp": "2025-01-15T15:00:00Z",
    }
    vec = build_feature_vector(unseen_log, endpoint_stats=ep_stats, global_stats=gl_stats)
    assert vec.shape == (17,)
    assert np.isfinite(vec).all()
    assert vec[FEATURE_NAMES.index("endpoint_freq")] == 0.0
    assert vec[FEATURE_NAMES.index("latency_ratio_to_endpoint_avg")] == pytest.approx(
        300.0 / (gl_stats["avg_latency_ms"] + EPSILON), rel=1e-6
    )

    # Inference must not refit scaler
    assert np.allclose(get_scaler().mean_, mean_before)
    set_scaler(None)


def test_empty_dataframe_returns_empty_17_columns():
    empty_df = pd.DataFrame(columns=["method", "endpoint", "status_code", "latency_ms", "payload_size_bytes", "request_timestamp"])
    out = build_feature_frame(empty_df, fit_scaler=False)
    assert out.empty
    assert list(out.columns) == FEATURE_NAMES
