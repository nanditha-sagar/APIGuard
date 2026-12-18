"""Deterministic test case generator for APIGuard anomalies."""

import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.anomaly_score import AnomalyScore
from app.models.test_case import GeneratedTestCase

# Ordered by severity/importance for deterministic primary flag selection
FLAG_PRIORITY_ORDER: List[str] = [
    "5xx_status",
    "extreme_latency",
    "high_latency",
    "4xx_status",
    "large_payload",
    "method_mismatch",
    "high_error_rate_endpoint",
    "unusual_hour",
    "rare_endpoint",
    "latency_spike",
    "payload_spike",
]

FLAG_TEST_SPEC: Dict[str, Dict[str, str]] = {
    "extreme_latency": {"test_type": "load", "priority": "high"},
    "high_latency": {"test_type": "load", "priority": "high"},
    "5xx_status": {"test_type": "negative", "priority": "high"},
    "4xx_status": {"test_type": "negative", "priority": "medium"},
    "large_payload": {"test_type": "boundary", "priority": "medium"},
    "unusual_hour": {"test_type": "security", "priority": "low"},
    "rare_endpoint": {"test_type": "smoke", "priority": "low"},
    "method_mismatch": {"test_type": "boundary", "priority": "low"},
    "high_error_rate_endpoint": {"test_type": "load", "priority": "low"},
    "latency_spike": {"test_type": "load", "priority": "low"},
    "payload_spike": {"test_type": "boundary", "priority": "low"},
}

SENSITIVE_HEADER_KEYS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
}


def select_primary_flag(flags: Optional[List[str]]) -> Optional[str]:
    """Select the highest-priority deterministic flag from a list of flags."""
    if not flags:
        return None
    flag_set = set(flags)
    for candidate in FLAG_PRIORITY_ORDER:
        if candidate in flag_set:
            return candidate
    return flags[0]


def _sanitize_headers(headers: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Copy headers while stripping sensitive credential/cookie fields."""
    if not isinstance(headers, dict):
        return {}
    return {
        str(k): v
        for k, v in headers.items()
        if str(k).lower() not in SENSITIVE_HEADER_KEYS
    }


def _parse_body(payload_preview: Optional[str]) -> Any:
    """Parse payload_preview as JSON if valid, otherwise return raw string or None."""
    if payload_preview is None:
        return None
    text = str(payload_preview).strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return payload_preview


def _build_case_for_flag(
    flag: Optional[str],
    anomaly: AnomalyScore,
) -> Dict[str, Any]:
    """Build a single deterministic test case dictionary for a given flag."""
    log = getattr(anomaly, "log", None)
    method = (getattr(log, "method", None) or "GET").upper()
    endpoint = getattr(log, "endpoint", None) or "/unknown"
    headers = _sanitize_headers(getattr(log, "request_headers", None))
    body = _parse_body(getattr(log, "payload_preview", None))
    flags = list(getattr(anomaly, "flags", None) or [])
    flags_str = ", ".join(flags) if flags else "ml_anomaly"

    spec = FLAG_TEST_SPEC.get(flag or "", {"test_type": "smoke", "priority": "low"})
    test_type = spec["test_type"]
    priority = spec["priority"]

    if flag in ("high_latency", "extreme_latency", "latency_spike"):
        title = f"Latency SLA test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Verify response latency stays within SLA."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": 200,
            "max_latency_ms": 1000,
            "assertions": ["status == 200", "latency_ms < 1000"],
        }
    elif flag == "5xx_status":
        title = f"5xx regression test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Reproduce the failing request and assert no 5xx responses."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "2xx",
            "assertions": ["status < 500", "latency_ms < 1000"],
        }
    elif flag == "4xx_status":
        title = f"4xx contract test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Validate client error response status and error envelope shape."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "4xx",
            "assertions": ["400 <= status < 500", "error_envelope_valid"],
        }
    elif flag in ("large_payload", "payload_spike"):
        title = f"Payload size limit test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Send oversized payload (max_allowed + 1 bytes) and expect 413."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body if body is not None else {"oversized": True},
            "expected_status": 413,
            "assertions": ["status == 413"],
        }
    elif flag == "unusual_hour":
        title = f"Off-hours access review for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Review authentication and rate-limiting controls for off-hours traffic."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "2xx_or_401_429",
            "assertions": ["auth_enforced", "rate_limit_headers_present"],
        }
    elif flag == "rare_endpoint":
        title = f"New endpoint smoke test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Execute basic happy-path smoke test for infrequently accessed endpoint."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "2xx",
            "assertions": ["status < 400"],
        }
    elif flag == "method_mismatch":
        title = f"GET-with-body rejection test for {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Send GET request with JSON body and expect 400."
        )
        suggested_request = {
            "method": "GET",
            "endpoint": endpoint,
            "headers": headers or {"content-type": "application/json"},
            "body": body if body is not None else {"unexpected": "payload"},
            "expected_status": 400,
            "assertions": ["status == 400"],
        }
    elif flag == "high_error_rate_endpoint":
        title = f"Endpoint reliability test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Run 50 concurrent requests and assert < 1% 5xx error rate."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "2xx",
            "concurrent_requests": 50,
            "assertions": ["5xx_rate < 0.01"],
        }
    else:
        title = f"Anomaly regression test for {method} {endpoint}"
        description = (
            f"Triggered by anomaly #{anomaly.id} (flags: {flags_str}). "
            f"Replay request pattern and verify healthy response."
        )
        suggested_request = {
            "method": method,
            "endpoint": endpoint,
            "headers": headers,
            "body": body,
            "expected_status": "2xx",
            "assertions": ["status < 500"],
        }

    return {
        "title": title[:255],
        "description": description,
        "test_type": test_type,
        "priority": priority,
        "suggested_request": suggested_request,
    }


def generate_test_case(anomaly: AnomalyScore) -> Dict[str, Any]:
    """Generate a single deterministic test case dictionary for an anomaly."""
    primary_flag = select_primary_flag(getattr(anomaly, "flags", None))
    return _build_case_for_flag(primary_flag, anomaly)


def generate_test_cases_for_anomaly(
    anomaly: AnomalyScore,
    include_secondary: bool = False,
) -> List[Dict[str, Any]]:
    """Generate one or more deterministic test case dictionaries for an anomaly."""
    flags = list(getattr(anomaly, "flags", None) or [])
    if not include_secondary or len(flags) <= 1:
        return [generate_test_case(anomaly)]

    ordered_flags = [f for f in FLAG_PRIORITY_ORDER if f in flags]
    for f in flags:
        if f not in ordered_flags:
            ordered_flags.append(f)

    cases: List[Dict[str, Any]] = []
    seen_keys = set()
    for flag in ordered_flags:
        case = _build_case_for_flag(flag, anomaly)
        dedup_key = (case["test_type"], case["title"])
        if dedup_key not in seen_keys:
            seen_keys.add(dedup_key)
            cases.append(case)
    return cases


def create_test_cases_for_anomaly(
    session: Session,
    anomaly: AnomalyScore,
    include_secondary: bool = False,
    user_id: Optional[int] = None,
) -> List[GeneratedTestCase]:
    """Persist test case(s) for an anomaly, returning existing ones to prevent duplicates."""
    resolved_user_id = user_id if user_id is not None else getattr(anomaly, "user_id", None)
    existing_query = session.query(GeneratedTestCase).filter(
        GeneratedTestCase.anomaly_id == anomaly.id
    )
    if resolved_user_id is not None:
        existing_query = existing_query.filter(GeneratedTestCase.user_id == resolved_user_id)
    existing = existing_query.order_by(GeneratedTestCase.id.asc()).all()
    if existing:
        return existing

    specs = generate_test_cases_for_anomaly(anomaly, include_secondary=include_secondary)
    created: List[GeneratedTestCase] = []
    for spec in specs:
        row = GeneratedTestCase(
            user_id=resolved_user_id,
            anomaly_id=anomaly.id,
            title=spec["title"],
            description=spec["description"],
            test_type=spec["test_type"],
            suggested_request=spec["suggested_request"],
            priority=spec["priority"],
            status="suggested",
        )
        session.add(row)
        created.append(row)

    session.commit()
    for row in created:
        session.refresh(row)
    return created


def create_test_case_for_anomaly(
    session: Session,
    anomaly: AnomalyScore,
    user_id: Optional[int] = None,
) -> GeneratedTestCase:
    """Persist (or return existing) primary test case for an anomaly."""
    cases = create_test_cases_for_anomaly(
        session,
        anomaly,
        include_secondary=False,
        user_id=user_id,
    )
    return cases[0]
