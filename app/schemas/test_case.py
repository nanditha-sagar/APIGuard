from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class TestCaseBase(BaseModel):
    title: str = Field(..., max_length=255)
    description: Optional[str] = None
    test_type: str = Field(..., max_length=50)
    suggested_request: Dict[str, Any] = Field(...)
    priority: str = Field("medium", max_length=10)
    status: str = Field("suggested", max_length=20)


class TestCaseCreate(TestCaseBase):
    anomaly_id: int


class TestCaseOut(TestCaseBase):
    id: int
    anomaly_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TestCaseListQuery(BaseModel):
    status: Optional[str] = Field(None, max_length=20)
    priority: Optional[str] = Field(None, max_length=10)
    test_type: Optional[str] = Field(None, max_length=50)
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=200)