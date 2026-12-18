from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ApiLogBase(BaseModel):
    method: str = Field(..., max_length=10)
    endpoint: str = Field(..., max_length=255)
    status_code: int = Field(..., ge=100, le=599)
    latency_ms: float = Field(..., ge=0)
    payload_size_bytes: int = Field(0, ge=0)
    request_timestamp: datetime
    ip_address: Optional[str] = Field(None, max_length=64)
    request_headers: Optional[Dict[str, Any]] = Field(default=None)
    payload_preview: Optional[str] = None


class ApiLogCreate(ApiLogBase):
    pass


class ApiLogOut(ApiLogBase):
    id: int
    user_id: Optional[int] = None
    request_hour: int
    created_at: datetime

    model_config = {"from_attributes": True}


class BatchLogRequest(BaseModel):
    logs: List[ApiLogCreate] = Field(..., max_length=1000)


class BatchLogResponse(BaseModel):
    accepted: int
    rejected: int
    anomaly_count: int


class AnomalySummary(BaseModel):
    score: float = Field(..., ge=0.0, le=1.0)
    is_anomaly: bool
    flags: List[str]


class LogIngestResponse(BaseModel):
    log_id: int
    anomaly: Optional[AnomalySummary] = None
    test_case_id: Optional[int] = None


class PaginatedLogsResponse(BaseModel):
    page: int
    page_size: int
    total: int
    items: List[ApiLogOut]