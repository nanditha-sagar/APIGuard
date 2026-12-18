"""API router for managing user-owned API keys (JWT-authenticated)."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_session
from app.models.user import AppUser
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreateResponse, ApiKeyOut
from app.services.api_keys import (
    create_api_key,
    list_api_keys,
    revoke_api_key,
    rotate_api_key,
)
from app.services.auth import get_current_user

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.get("", response_model=List[ApiKeyOut])
def get_keys(
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """List all API keys owned by the current authenticated user."""
    rows = list_api_keys(session, current_user.id)
    return [ApiKeyOut.model_validate(r) for r in rows]


@router.post("", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
def generate_key(
    payload: ApiKeyCreate,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Generate a new API key. Plaintext key is returned once and never stored."""
    row, plaintext_key = create_api_key(session, current_user.id, payload.name)
    return ApiKeyCreateResponse(
        key=ApiKeyOut.model_validate(row),
        plaintext_key=plaintext_key,
    )


@router.post("/{key_id}/revoke", response_model=ApiKeyOut)
def revoke_key(
    key_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Revoke an API key owned by the current user."""
    row = revoke_api_key(session, current_user.id, key_id)
    return ApiKeyOut.model_validate(row)


@router.post("/{key_id}/rotate", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
def rotate_key(
    key_id: int,
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Revoke an existing API key and issue a replacement key with the same name."""
    new_row, plaintext_key = rotate_api_key(session, current_user.id, key_id)
    return ApiKeyCreateResponse(
        key=ApiKeyOut.model_validate(new_row),
        plaintext_key=plaintext_key,
    )
