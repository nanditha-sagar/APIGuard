"""Synthetic API log generator and database seeding script for APIGuard.

Usage:
    python -m scripts.seed_logs --count 2000 --anomaly-rate 0.1 --seed 42
    python -m scripts.seed_logs --count 2000 --base-url http://localhost:8000
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
import random
from typing import List, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models.api_log import ApiLog
from app.schemas.log import ApiLogCreate
from app.services.ingestion import ingest_logs_batch
from app.services.model_registry import train_model


NORMAL_ENDPOINTS = [
    ("GET", "/api/v1/products"),
    ("POST", "/api/v1/orders"),
    ("GET", "/api/v1/users/101"),
    ("GET", "/api/v1/users/102"),
    ("PUT", "/api/v1/orders/55"),
]

ANOMALY_PATTERNS = [
    "5xx_latency",
    "extreme_latency",
    "large_payload",
    "unusual_hour",
    "rare_endpoint",
    "method_mismatch",
    "4xx_offhours",
]


def generate_synthetic_logs(
    count: int = 2000,
    anomaly_rate: float = 0.1,
    seed: int = 42,
) -> List[ApiLogCreate]:
    """Generate reproducible synthetic normal and anomalous API logs."""
    if count < 1:
        raise ValueError("count must be at least 1.")
    if not (0.0 <= anomaly_rate <= 1.0):
        raise ValueError("anomaly_rate must be between 0.0 and 1.0.")

    rng = random.Random(seed)
    anomaly_count = int(round(count * anomaly_rate))
    normal_count = count - anomaly_count
    base_date = datetime(2025, 1, 15, 0, 0, 0, tzinfo=timezone.utc)

    logs: List[ApiLogCreate] = []

    for i in range(normal_count):
        method, endpoint = rng.choice(NORMAL_ENDPOINTS)
        hour = rng.randint(8, 20)
        ts = base_date + timedelta(
            days=rng.randint(0, 6),
            hours=hour,
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )
        status_code = 201 if method == "POST" else 200
        payload_size = rng.randint(0, 2048) if method in ("POST", "PUT") else rng.randint(0, 256)
        logs.append(
            ApiLogCreate(
                method=method,
                endpoint=endpoint,
                status_code=status_code,
                latency_ms=round(rng.uniform(50.0, 400.0), 2),
                payload_size_bytes=payload_size,
                request_timestamp=ts,
                ip_address=f"10.0.1.{rng.randint(10, 200)}",
                user_id=f"user_{rng.randint(100, 999)}",
                request_headers={"content-type": "application/json"},
                payload_preview='{"item":"widget"}' if method in ("POST", "PUT") else None,
            )
        )

    for i in range(anomaly_count):
        pattern = ANOMALY_PATTERNS[i % len(ANOMALY_PATTERNS)]
        day_offset = rng.randint(0, 6)
        minute = rng.randint(0, 59)
        second = rng.randint(0, 59)

        method = "POST"
        endpoint = "/api/v1/orders"
        status_code = 500
        latency_ms = round(rng.uniform(3500.0, 9500.0), 2)
        payload_size = rng.randint(128, 2048)
        hour = rng.choice([0, 1, 2, 3, 4, 5, 23])
        preview = '{"order_id":999}'

        if pattern == "5xx_latency":
            status_code = rng.choice([500, 502, 503])
            latency_ms = round(rng.uniform(3500.0, 9000.0), 2)
        elif pattern == "extreme_latency":
            status_code = 504
            latency_ms = round(rng.uniform(10500.0, 15000.0), 2)
        elif pattern == "large_payload":
            status_code = 413
            payload_size = rng.randint(150_000, 300_000)
            latency_ms = round(rng.uniform(1200.0, 4000.0), 2)
            preview = '{"bulk":"oversized_payload"}'
        elif pattern == "unusual_hour":
            status_code = 401
            hour = rng.randint(0, 4)
            latency_ms = round(rng.uniform(200.0, 600.0), 2)
        elif pattern == "rare_endpoint":
            method = "GET"
            endpoint = "/api/v1/admin/export"
            status_code = 500
            latency_ms = round(rng.uniform(2000.0, 6000.0), 2)
            preview = None
        elif pattern == "method_mismatch":
            method = "GET"
            endpoint = "/api/v1/products"
            status_code = 400
            payload_size = rng.randint(2048, 4096)
            latency_ms = round(rng.uniform(150.0, 450.0), 2)
            preview = '{"unexpected":"body"}'
        elif pattern == "4xx_offhours":
            method = "POST"
            endpoint = "/api/v1/users/101"
            status_code = 422
            hour = 2
            latency_ms = round(rng.uniform(120.0, 350.0), 2)

        ts = base_date + timedelta(days=day_offset, hours=hour, minutes=minute, seconds=second)
        logs.append(
            ApiLogCreate(
                method=method,
                endpoint=endpoint,
                status_code=status_code,
                latency_ms=latency_ms,
                payload_size_bytes=payload_size,
                request_timestamp=ts,
                ip_address=f"10.0.9.{rng.randint(10, 99)}",
                user_id=f"user_{rng.randint(100, 999)}",
                request_headers={"content-type": "application/json"},
                payload_preview=preview,
            )
        )

    rng.shuffle(logs)
    return logs


def seed_database_direct(
    session: Session,
    count: int = 2000,
    anomaly_rate: float = 0.1,
    seed: int = 42,
    force: bool = False,
    train: bool = True,
) -> dict:
    """Seed logs directly using ingestion service and optionally train the model."""
    existing_count = session.query(ApiLog).count()
    if existing_count > 0 and not force:
        return {
            "skipped": True,
            "reason": f"Database already contains {existing_count} logs. Pass --force to append anyway.",
            "existing_count": existing_count,
        }

    logs = generate_synthetic_logs(count=count, anomaly_rate=anomaly_rate, seed=seed)
    total_accepted = 0
    total_rejected = 0
    total_anomalies = 0

    chunk_size = 500
    for start in range(0, len(logs), chunk_size):
        res = ingest_logs_batch(session, logs[start : start + chunk_size])
        total_accepted += res.accepted
        total_rejected += res.rejected
        total_anomalies += res.anomaly_count

    train_result = None
    if train and total_accepted >= 10:
        train_result = train_model(
            session=session,
            window_size=max(count, settings.MODEL_TRAIN_WINDOW),
            contamination=anomaly_rate if 0.0 < anomaly_rate <= 0.5 else settings.MODEL_CONTAMINATION,
        )

    return {
        "skipped": False,
        "accepted": total_accepted,
        "rejected": total_rejected,
        "anomaly_count": total_anomalies,
        "train_result": train_result,
    }


def seed_via_http(
    base_url: str,
    count: int = 2000,
    anomaly_rate: float = 0.1,
    seed: int = 42,
    force: bool = False,
    train: bool = True,
) -> dict:
    """Seed logs via POST /api/v1/logs/batch and train via POST /api/v1/model/train."""
    base = base_url.rstrip("/")
    with httpx.Client(timeout=60.0) as client:
        if not force:
            existing_resp = client.get(f"{base}/api/v1/logs?page=1&page_size=1")
            existing_resp.raise_for_status()
            existing_total = existing_resp.json().get("total", 0)
            if existing_total > 0:
                return {
                    "skipped": True,
                    "reason": f"API already contains {existing_total} logs. Pass --force to append anyway.",
                    "existing_count": existing_total,
                }

        logs = generate_synthetic_logs(count=count, anomaly_rate=anomaly_rate, seed=seed)
        total_accepted = 0
        total_rejected = 0
        total_anomalies = 0

        chunk_size = 500
        for start in range(0, len(logs), chunk_size):
            payload = {"logs": [log.model_dump(mode="json") for log in logs[start : start + chunk_size]]}
            resp = client.post(f"{base}/api/v1/logs/batch", json=payload)
            resp.raise_for_status()
            data = resp.json()
            total_accepted += data["accepted"]
            total_rejected += data["rejected"]
            total_anomalies += data["anomaly_count"]

        train_result = None
        if train and total_accepted >= 10:
            contamination = anomaly_rate if 0.0 < anomaly_rate <= 0.5 else settings.MODEL_CONTAMINATION
            train_resp = client.post(
                f"{base}/api/v1/model/train",
                json={"window_size": count, "contamination": contamination},
            )
            train_resp.raise_for_status()
            train_result = train_resp.json()

        return {
            "skipped": False,
            "accepted": total_accepted,
            "rejected": total_rejected,
            "anomaly_count": total_anomalies,
            "train_result": train_result,
        }


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic API logs for APIGuard.")
    parser.add_argument("--count", type=int, default=2000, help="Number of logs to generate.")
    parser.add_argument("--anomaly-rate", type=float, default=0.1, help="Fraction of anomalous logs (0.0-1.0).")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    parser.add_argument("--base-url", type=str, default=None, help="Optional API base URL (e.g. http://localhost:8000).")
    parser.add_argument("--force", action="store_true", help="Seed even if logs already exist in the database.")
    parser.add_argument("--no-train", action="store_true", help="Skip automatic model training after seeding.")
    args = parser.parse_args(argv)

    if args.base_url:
        summary = seed_via_http(
            base_url=args.base_url,
            count=args.count,
            anomaly_rate=args.anomaly_rate,
            seed=args.seed,
            force=args.force,
            train=not args.no_train,
        )
    else:
        Base.metadata.create_all(bind=engine)
        session = SessionLocal()
        try:
            summary = seed_database_direct(
                session=session,
                count=args.count,
                anomaly_rate=args.anomaly_rate,
                seed=args.seed,
                force=args.force,
                train=not args.no_train,
            )
        finally:
            session.close()

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
