"""API key lifecycle management, X-API-Key authentication, and sliding-window rate limiting."""

from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import secrets
import threading
import time
from typing import Deque, Dict, List, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.api_key import ApiKey

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
_rate_limit_lock = threading.Lock()
_rate_limit_buckets: Dict[int, Deque[float]] = {}


def clear_rate_limits() -> None:
    """Clear in-memory rate limit buckets (used in tests)."""
    with _rate_limit_lock:
        _rate_limit_buckets.clear()


def _generate_raw_key() -> Tuple[str, str, str]:
    """Generate a cryptographically secure API key, its prefix, and SHA-256 hash."""
    prefix_token = secrets.token_hex(4)
    secret_part = secrets.token_urlsafe(32)
    raw_key = f"apg_{prefix_token}_{secret_part}"
    key_prefix = raw_key[:12]  # e.g. apg_a1b2c3d4
    key_hash = hash_api_key(raw_key)
    return raw_key, key_prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    """Compute SHA-256 hex digest of an API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def create_api_key(session: Session, user_id: int, name: str) -> Tuple[ApiKey, str]:
    """Create and persist a new hashed API key for user_id, returning (model, plaintext_key)."""
    raw_key, key_prefix, key_hash = _generate_raw_key()
    row = ApiKey(
        user_id=user_id,
        name=name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        is_active=True,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row, raw_key


def list_api_keys(session: Session, user_id: int) -> List[ApiKey]:
    """List all API keys owned by user_id ordered newest first."""
    return (
        session.query(ApiKey)
        .filter(ApiKey.user_id == user_id)
        .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
        .all()
    )


def revoke_api_key(session: Session, user_id: int, key_id: int) -> ApiKey:
    """Revoke an API key owned by user_id."""
    row = (
        session.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.user_id == user_id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"API key {key_id} not found.",
        )
    if row.is_active:
        row.is_active = False
        row.revoked_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(row)
    return row


def rotate_api_key(session: Session, user_id: int, key_id: int) -> Tuple[ApiKey, str]:
    """Revoke an existing API key and issue a replacement key with the same name."""
    old_row = (
        session.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.user_id == user_id)
        .first()
    )
    if old_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"API key {key_id} not found.",
        )

    old_name = old_row.name
    if old_row.is_active:
        old_row.is_active = False
        old_row.revoked_at = datetime.now(timezone.utc)

    raw_key, key_prefix, key_hash = _generate_raw_key()
    new_row = ApiKey(
        user_id=user_id,
        name=old_name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        is_active=True,
    )
    session.add(new_row)
    session.commit()
    session.refresh(new_row)
    return new_row, raw_key


def _check_rate_limit(key_id: int) -> None:
    """Enforce per-key sliding-window rate limiting."""
    limit = settings.INGEST_RATE_LIMIT_REQUESTS
    window = settings.INGEST_RATE_LIMIT_WINDOW_SECONDS
    if limit <= 0 or window <= 0:
        return

    now = time.monotonic()
    cutoff = now - window
    with _rate_limit_lock:
        bucket = _rate_limit_buckets.setdefault(key_id, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window - (now - bucket[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="API key ingestion rate limit exceeded.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


def get_api_key_record(
    raw_key: str = Depends(_api_key_header),
    session: Session = Depends(get_session),
) -> ApiKey:
    """Authenticate an external request via X-API-Key, enforce rate limits, and update last_used_at."""
    if not raw_key or not raw_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header.",
        )

    candidate_hash = hash_api_key(raw_key.strip())
    record = session.query(ApiKey).filter(ApiKey.key_hash == candidate_hash).first()
    if record is None or not hmac.compare_digest(record.key_hash, candidate_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
        )

    if not record.is_active or record.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has been revoked or is inactive.",
        )

    if record.owner is None or not record.owner.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key owner account is inactive.",
        )

    _check_rate_limit(record.id)

    record.last_used_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(record)
    return record
