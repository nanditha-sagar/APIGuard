"""Authentication service using Argon2id password hashing and signed JWT tokens."""

from collections import deque
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any, Deque, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.user import AppUser
from app.schemas.auth import SignupRequest

_password_hasher = PasswordHasher()
_bearer_scheme = HTTPBearer(auto_error=False)
_auth_rate_lock = threading.Lock()
_auth_rate_buckets: Dict[str, Deque[float]] = {}


def clear_auth_rate_limits() -> None:
    """Clear login rate-limit buckets (used in tests)."""
    with _auth_rate_lock:
        _auth_rate_buckets.clear()


def check_login_rate_limit(client_ip: str, email: str) -> None:
    """Enforce sliding-window rate limiting on login attempts."""
    limit = settings.AUTH_RATE_LIMIT_REQUESTS
    window = settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
    if limit <= 0 or window <= 0:
        return

    key = f"{client_ip}:{normalize_email(email)}"
    now = time.monotonic()
    cutoff = now - window
    with _auth_rate_lock:
        bucket = _auth_rate_buckets.setdefault(key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window - (now - bucket[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


def normalize_email(email: str) -> str:
    """Normalize an email address for consistent storage and lookup."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _get_jwt_secret() -> str:
    secret = (settings.JWT_SECRET_KEY or "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")
    return secret


def create_access_token(
    subject: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a signed HS256 JWT access token with issued-at and expiration claims."""
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and verify JWT signature and expiration."""
    return jwt.decode(
        token,
        _get_jwt_secret(),
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )


def register_user(session: Session, payload: SignupRequest) -> AppUser:
    """Register a new active user with a normalized unique email and hashed password."""
    email = normalize_email(str(payload.email))
    existing = session.query(AppUser).filter(AppUser.email == email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = AppUser(
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate_user(session: Session, email: str, password: str) -> AppUser:
    """Verify credentials and account status without revealing email existence."""
    norm_email = normalize_email(email)
    user = session.query(AppUser).filter(AppUser.email == norm_email).first()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive.",
        )
    return user


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    session: Session = Depends(get_session),
) -> AppUser:
    """Resolve the currently authenticated user from Bearer header or HttpOnly cookie."""
    token: Optional[str] = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    elif settings.COOKIE_NAME in request.cookies:
        token = request.cookies.get(settings.COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = decode_access_token(token)
        user_id = int(claims["sub"])
    except (InvalidTokenError, KeyError, ValueError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = session.query(AppUser).filter(AppUser.id == user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
