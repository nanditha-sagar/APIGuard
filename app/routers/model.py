"""API router for per-user ML model training and status."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.user import AppUser
from app.services.auth import get_current_user
from app.services.model_registry import get_model_status, train_model

router = APIRouter(prefix="/model", tags=["model"])


class TrainRequest(BaseModel):
    window_size: int = Field(default=settings.MODEL_TRAIN_WINDOW, ge=1)
    contamination: float = Field(default=settings.MODEL_CONTAMINATION, gt=0.0, le=0.5)


class TrainResponse(BaseModel):
    model_version: str
    trained_on: int
    anomaly_ratio: float
    trained_at: str


class ModelStatusResponse(BaseModel):
    loaded: bool
    model_version: Optional[str] = None
    trained_at: Optional[str] = None
    n_estimators: Optional[int] = None
    contamination: Optional[float] = None
    training_status: str = "idle"
    last_error: Optional[str] = None
    trained_on: Optional[int] = None
    eligible_logs: int = 0
    next_train_at: int = 500
    progress_percent: float = 0.0


@router.post("/train", response_model=TrainResponse)
def train_model_endpoint(
    payload: TrainRequest = TrainRequest(),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Train a user-isolated Isolation Forest model on the current user's latest N logs."""
    try:
        result = train_model(
            session=session,
            window_size=payload.window_size,
            contamination=payload.contamination,
            user_id=current_user.id,
        )
        return TrainResponse(**result)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Model training failed.",
        )


@router.get("/status", response_model=ModelStatusResponse)
def model_status_endpoint(
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """Return current user's ML model load state, training status, and progress."""
    return ModelStatusResponse(**get_model_status(user_id=current_user.id, session=session))
