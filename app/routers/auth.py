"""API router for user registration, login, logout, and current profile."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.user import AppUser
from app.models.user_preference import UserPreference
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    PreferencesOut,
    PreferencesUpdate,
    SignupRequest,
    SignupResponse,
    UserOut,
)
from app.services.auth import (
    authenticate_user,
    check_login_rate_limit,
    create_access_token,
    get_current_user,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    session: Session = Depends(get_session),
):
    """Register a new user account."""
    user = register_user(session, payload)
    return SignupResponse(
        message="Account created successfully.",
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Authenticate a user, issue a signed JWT, and set an HttpOnly session cookie."""
    client_ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_ip, str(payload.email))
    user = authenticate_user(session, str(payload.email), payload.password)
    expire_minutes = (
        settings.JWT_REMEMBER_TOKEN_EXPIRE_MINUTES
        if payload.remember_me
        else settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    expires_delta = timedelta(minutes=expire_minutes)
    token = create_access_token(subject=str(user.id), expires_delta=expires_delta)

    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(settings.APP_ENV.lower() == "production"),
        max_age=int(expires_delta.total_seconds()),
        path="/",
    )

    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(response: Response):
    """Clear the HttpOnly authentication cookie."""
    response.delete_cookie(key=settings.COOKIE_NAME, path="/")
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def read_current_user(current_user: AppUser = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return UserOut.model_validate(current_user)


@router.get("/preferences", response_model=PreferencesOut)
def get_user_preferences(
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Return the current user's personalized preferences (creating defaults if absent)."""
    pref = (
        session.query(UserPreference)
        .filter(UserPreference.user_id == current_user.id)
        .first()
    )
    if pref is None:
        pref = UserPreference(user_id=current_user.id, preferences={})
        session.add(pref)
        session.commit()
        session.refresh(pref)
    return PreferencesOut.model_validate(pref)


@router.put("/preferences", response_model=PreferencesOut)
def update_user_preferences(
    payload: PreferencesUpdate,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Create or update the current user's personalized preferences."""
    pref = (
        session.query(UserPreference)
        .filter(UserPreference.user_id == current_user.id)
        .first()
    )
    if pref is None:
        pref = UserPreference(user_id=current_user.id, preferences=dict(payload.preferences))
        session.add(pref)
    else:
        merged = dict(pref.preferences or {})
        merged.update(payload.preferences)
        pref.preferences = merged
    session.commit()
    session.refresh(pref)
    return PreferencesOut.model_validate(pref)
