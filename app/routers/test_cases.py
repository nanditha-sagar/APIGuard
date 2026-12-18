"""API router for querying generated test cases (scoped to authenticated user)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models.test_case import GeneratedTestCase
from app.models.user import AppUser
from app.schemas.test_case import TestCaseOut
from app.services.auth import get_current_user

router = APIRouter(prefix="/test-cases", tags=["test-cases"])


@router.get("", response_model=Dict[str, Any])
def list_test_cases(
    status_filter: Optional[str] = Query(None, alias="status", max_length=20),
    priority: Optional[str] = Query(None, max_length=10),
    test_type: Optional[str] = Query(None, max_length=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.PAGINATION_DEFAULT_SIZE, ge=1, le=settings.PAGINATION_MAX_SIZE),
    session: Session = Depends(get_session),
    current_user: AppUser = Depends(get_current_user),
):
    """List generated test cases owned by the current user."""
    query = session.query(GeneratedTestCase).filter(GeneratedTestCase.user_id == current_user.id)

    if status_filter:
        query = query.filter(GeneratedTestCase.status == status_filter)
    if priority:
        query = query.filter(GeneratedTestCase.priority == priority)
    if test_type:
        query = query.filter(GeneratedTestCase.test_type == test_type)

    total = query.count()
    rows = (
        query.order_by(GeneratedTestCase.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": [TestCaseOut.model_validate(row) for row in rows],
    }
