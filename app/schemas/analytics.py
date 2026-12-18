"""Pydantic v2 schemas for advanced API analytics and explainable anomaly insights."""

from typing import Dict, List, Optional
from pydantic import BaseModel


class EndpointLatencyMetrics(BaseModel):
    endpoint: str
    method: str
    request_count: int
    avg_latency_ms: float
    median_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    error_count: int
    error_rate: float
    anomaly_count: int


class TimeSeriesPoint(BaseModel):
    bucket: str
    request_count: int
    avg_latency_ms: float
    error_count: int
    anomaly_count: int


class StatusDistribution(BaseModel):
    groups: Dict[str, int]
    by_code: Dict[str, int]


class AnalyticsOverviewResponse(BaseModel):
    range: str
    total_requests: int
    total_errors: int
    error_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    status_distribution: StatusDistribution
    endpoints: List[EndpointLatencyMetrics]
    slowest_endpoints: List[EndpointLatencyMetrics]
    failing_endpoints: List[EndpointLatencyMetrics]
    timeseries: List[TimeSeriesPoint]


class EndpointComparisonSeries(BaseModel):
    endpoint: str
    metrics: EndpointLatencyMetrics
    timeseries: List[TimeSeriesPoint]


class EndpointCompareResponse(BaseModel):
    range: str
    series: List[EndpointComparisonSeries]


class FeatureContribution(BaseModel):
    feature: str
    label: str
    value: float
    baseline: float
    contribution_score: float
    reason: str


class RuleFlagExplanation(BaseModel):
    flag: str
    severity: str
    description: str


class AnomalyInsightsResponse(BaseModel):
    anomaly_id: int
    score: float
    is_anomaly: bool
    model_version: Optional[str] = None
    summary: str
    feature_contributions: List[FeatureContribution]
    flag_explanations: List[RuleFlagExplanation]
