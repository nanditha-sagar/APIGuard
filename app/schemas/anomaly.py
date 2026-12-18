from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.log import ApiLogOut
from app.schemas.test_case import TestCaseOut


class FlagOut(BaseModel):
    name: str


class AnomalyLogSummary(BaseModel):
    method: str
    endpoint: str
    status_code: int
    latency_ms: float
    request_timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


class AnomalyOut(BaseModel):
    id: int
    log_id: int
    score: float = Field(..., ge=0.0, le=1.0)
    is_anomaly: bool
    flags: List[str]
    model_version: Optional[str] = None
    log: Optional[AnomalyLogSummary] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AnomalyDetail(BaseModel):
    id: int
    log_id: int
    score: float = Field(..., ge=0.0, le=1.0)
    is_anomaly: bool
    flags: List[str]
    model_version: Optional[str] = None
    created_at: datetime
    log: Optional[ApiLogOut] = None
    test_cases: List[TestCaseOut] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)