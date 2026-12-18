"""External API-key-protected log ingestion router."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_session
from app.models.api_key import ApiKey
from app.schemas.log import (
    ApiLogCreate,
    BatchLogRequest,
    BatchLogResponse,
    LogIngestResponse,
)
from app.services.api_keys import get_api_key_record
from app.services.ingestion import ingest_log, ingest_logs_batch

router = APIRouter(prefix="/ingest", tags=["external-ingest"])


@router.post("/logs", response_model=LogIngestResponse, status_code=status.HTTP_201_CREATED)
def external_ingest_log(
    log_in: ApiLogCreate,
    session: Session = Depends(get_session),
    api_key: ApiKey = Depends(get_api_key_record),
):
    """Ingest a single API log from an external application using X-API-Key."""
    try:
        return ingest_log(session, log_in, user_id=api_key.user_id)
    except Exception:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest log entry.",
        )


@router.post("/logs/batch", response_model=BatchLogResponse, status_code=status.HTTP_201_CREATED)
def external_ingest_logs_batch(
    batch: BatchLogRequest,
    session: Session = Depends(get_session),
    api_key: ApiKey = Depends(get_api_key_record),
):
    """Batch ingest up to 1000 API logs from an external application using X-API-Key."""
    return ingest_logs_batch(session, batch.logs, user_id=api_key.user_id)
