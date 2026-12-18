export interface HealthResponse {
  status: string;
  model_loaded: boolean;
  db: string;
}

export interface ApiLogCreate {
  method: string;
  endpoint: string;
  status_code: number;
  latency_ms: number;
  payload_size_bytes?: number;
  request_timestamp: string;
  ip_address?: string | null;
  user_id?: string | null;
  request_headers?: Record<string, unknown> | null;
  payload_preview?: string | null;
}

export interface ApiLogOut {
  id: number;
  method: string;
  endpoint: string;
  status_code: number;
  latency_ms: number;
  payload_size_bytes: number;
  request_timestamp: string;
  request_hour: number;
  ip_address?: string | null;
  user_id?: string | null;
  request_headers?: Record<string, unknown> | null;
  payload_preview?: string | null;
  created_at: string;
}

export interface AnomalySummary {
  score: number;
  is_anomaly: boolean;
  flags: string[];
}

export interface LogIngestResponse {
  log_id: number;
  anomaly: AnomalySummary | null;
  test_case_id: number | null;
}

export interface BatchLogResponse {
  accepted: number;
  rejected: number;
  anomaly_count: number;
}

export interface PaginatedResponse<T> {
  page: number;
  page_size: number;
  total: number;
  items: T[];
}

export interface AnomalyLogSummary {
  method: string;
  endpoint: string;
  status_code: number;
  latency_ms: number;
  request_timestamp: string;
}

export interface TestCaseOut {
  id: number;
  anomaly_id: number;
  title: string;
  description: string | null;
  test_type: string;
  suggested_request: {
    method?: string;
    endpoint?: string;
    headers?: Record<string, unknown>;
    body?: unknown;
    expected_status?: string | number;
    max_latency_ms?: number;
    concurrent_requests?: number;
    assertions?: string[];
    [key: string]: unknown;
  };
  priority: string;
  status: string;
  created_at: string;
}

export interface AnomalyOut {
  id: number;
  log_id: number;
  score: number;
  is_anomaly: boolean;
  flags: string[];
  model_version: string | null;
  log: AnomalyLogSummary | null;
  created_at: string;
}

export interface AnomalyDetail {
  id: number;
  log_id: number;
  score: number;
  is_anomaly: boolean;
  flags: string[];
  model_version: string | null;
  created_at: string;
  log: ApiLogOut | null;
  test_cases: TestCaseOut[];
}

export interface ModelStatusResponse {
  loaded: boolean;
  model_version: string | null;
  trained_at: string | null;
  n_estimators: number | null;
  contamination: number | null;
  training_status: "idle" | "training" | "failed" | string;
  last_error: string | null;
  trained_on: number | null;
  eligible_logs: number;
  next_train_at: number;
  progress_percent: number;
}

export interface TrainRequest {
  window_size: number;
  contamination: number;
}

export interface TrainResponse {
  model_version: string;
  trained_on: number;
  anomaly_ratio: number;
  trained_at: string;
}

export interface TopFlaggedEndpoint {
  endpoint: string;
  anomaly_count: number;
}

export interface StatsResponse {
  total_logs: number;
  total_anomalies: number;
  anomaly_rate: number;
  top_flagged_endpoints: TopFlaggedEndpoint[];
  flag_distribution: Record<string, number>;
  anomalies_by_hour: Record<string, number>;
}

export interface UserOut {
  id: number;
  full_name: string;
  email: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface SignupRequest {
  full_name: string;
  email: string;
  password: string;
}

export interface SignupResponse {
  message: string;
  user: UserOut;
}

export interface LoginRequest {
  email: string;
  password: string;
  remember_me?: boolean;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserOut;
}

export interface ApiKeyOut {
  id: number;
  name: string;
  key_prefix: string;
  is_active: boolean;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

export interface ApiKeyCreateResponse {
  key: ApiKeyOut;
  plaintext_key: string;
}

export type NotificationCategory =
  | "High Latency"
  | "Server Errors"
  | "Suspicious Requests"
  | "Payload Anomalies";

export interface NotificationOut {
  id: number;
  anomaly_id: number;
  category: NotificationCategory | string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface NotificationListResponse {
  page: number;
  page_size: number;
  total: number;
  unread_count: number;
  items: NotificationOut[];
}

export interface NotificationPreferences {
  enabled: boolean;
  min_score: number;
  categories: Record<NotificationCategory, boolean>;
}

export interface UserPreferencesResponse {
  user_id: number;
  preferences: {
    notifications?: Partial<NotificationPreferences>;
    [key: string]: unknown;
  };
  updated_at: string;
}

export interface EndpointLatencyMetrics {
  endpoint: string;
  method: string;
  request_count: number;
  avg_latency_ms: number;
  median_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  error_count: number;
  error_rate: number;
  anomaly_count: number;
}

export interface TimeSeriesPoint {
  bucket: string;
  request_count: number;
  avg_latency_ms: number;
  error_count: number;
  anomaly_count: number;
}

export interface AnalyticsOverviewResponse {
  range: string;
  total_requests: number;
  total_errors: number;
  error_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  status_distribution: {
    groups: Record<string, number>;
    by_code: Record<string, number>;
  };
  endpoints: EndpointLatencyMetrics[];
  slowest_endpoints: EndpointLatencyMetrics[];
  failing_endpoints: EndpointLatencyMetrics[];
  timeseries: TimeSeriesPoint[];
}

export interface EndpointComparisonSeries {
  endpoint: string;
  metrics: EndpointLatencyMetrics;
  timeseries: TimeSeriesPoint[];
}

export interface EndpointCompareResponse {
  range: string;
  series: EndpointComparisonSeries[];
}

export interface FeatureContribution {
  feature: string;
  label: string;
  value: number;
  baseline: number;
  contribution_score: number;
  reason: string;
}

export interface RuleFlagExplanation {
  flag: string;
  severity: string;
  description: string;
}

export interface AnomalyInsightsResponse {
  anomaly_id: number;
  score: number;
  is_anomaly: boolean;
  model_version: string | null;
  summary: string;
  feature_contributions: FeatureContribution[];
  flag_explanations: RuleFlagExplanation[];
}
