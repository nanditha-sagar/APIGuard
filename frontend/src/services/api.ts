import type {
  AnalyticsOverviewResponse,
  AnomalyDetail,
  AnomalyInsightsResponse,
  AnomalyOut,
  ApiKeyCreateResponse,
  ApiKeyOut,
  ApiLogCreate,
  ApiLogOut,
  AuthTokenResponse,
  BatchLogResponse,
  EndpointCompareResponse,
  HealthResponse,
  LogIngestResponse,
  LoginRequest,
  ModelStatusResponse,
  NotificationListResponse,
  NotificationOut,
  PaginatedResponse,
  SignupRequest,
  SignupResponse,
  StatsResponse,
  TestCaseOut,
  TrainRequest,
  TrainResponse,
  UserOut,
  UserPreferencesResponse,
} from "../types/api";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data?.detail)) {
        message = data.detail
          .map((d: { loc?: unknown[]; msg?: string }) =>
            `${Array.isArray(d.loc) ? d.loc.join(".") : "field"}: ${d.msg ?? "invalid"}`
          )
          .join("; ");
      }
    } catch {
      // keep fallback message
    }
    throw new ApiError(response.status, message);
  }

  return (await response.json()) as T;
}

function toQueryString(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/health");
  },

  getStats(): Promise<StatsResponse> {
    return request<StatsResponse>("/api/v1/stats");
  },

  getLogs(params: {
    endpoint?: string;
    method?: string;
    status_code?: number;
    is_anomaly?: boolean;
    from?: string;
    to?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<ApiLogOut>> {
    return request<PaginatedResponse<ApiLogOut>>(`/api/v1/logs${toQueryString(params)}`);
  },

  ingestLog(payload: ApiLogCreate): Promise<LogIngestResponse> {
    return request<LogIngestResponse>("/api/v1/logs", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  ingestLogsBatch(logs: ApiLogCreate[]): Promise<BatchLogResponse> {
    return request<BatchLogResponse>("/api/v1/logs/batch", {
      method: "POST",
      body: JSON.stringify({ logs }),
    });
  },

  getAnomalies(params: {
    flag?: string;
    endpoint?: string;
    min_score?: number;
    from?: string;
    to?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<AnomalyOut>> {
    return request<PaginatedResponse<AnomalyOut>>(`/api/v1/anomalies${toQueryString(params)}`);
  },

  getAnomalyDetail(id: number): Promise<AnomalyDetail> {
    return request<AnomalyDetail>(`/api/v1/anomalies/${id}`);
  },

  generateTestCase(anomalyId: number): Promise<TestCaseOut> {
    return request<TestCaseOut>(`/api/v1/anomalies/${anomalyId}/generate-test-case`, {
      method: "POST",
    });
  },

  getTestCases(params: {
    status?: string;
    priority?: string;
    test_type?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<TestCaseOut>> {
    return request<PaginatedResponse<TestCaseOut>>(`/api/v1/test-cases${toQueryString(params)}`);
  },

  getModelStatus(): Promise<ModelStatusResponse> {
    return request<ModelStatusResponse>("/api/v1/model/status");
  },

  trainModel(payload: TrainRequest): Promise<TrainResponse> {
    return request<TrainResponse>("/api/v1/model/train", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  signup(payload: SignupRequest): Promise<SignupResponse> {
    return request<SignupResponse>("/api/v1/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(payload: LoginRequest): Promise<AuthTokenResponse> {
    return request<AuthTokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  logout(): Promise<{ message: string }> {
    return request<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
  },

  getMe(): Promise<UserOut> {
    return request<UserOut>("/api/v1/auth/me");
  },

  getApiKeys(): Promise<ApiKeyOut[]> {
    return request<ApiKeyOut[]>("/api/v1/api-keys");
  },

  createApiKey(name: string): Promise<ApiKeyCreateResponse> {
    return request<ApiKeyCreateResponse>("/api/v1/api-keys", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  },

  revokeApiKey(keyId: number): Promise<ApiKeyOut> {
    return request<ApiKeyOut>(`/api/v1/api-keys/${keyId}/revoke`, {
      method: "POST",
    });
  },

  rotateApiKey(keyId: number): Promise<ApiKeyCreateResponse> {
    return request<ApiKeyCreateResponse>(`/api/v1/api-keys/${keyId}/rotate`, {
      method: "POST",
    });
  },

  getNotifications(params?: {
    unread_only?: boolean;
    category?: string;
    page?: number;
    page_size?: number;
  }): Promise<NotificationListResponse> {
    return request<NotificationListResponse>(
      `/api/v1/notifications${toQueryString(params ?? {})}`
    );
  },

  markNotificationRead(notificationId: number): Promise<NotificationOut> {
    return request<NotificationOut>(`/api/v1/notifications/${notificationId}/read`, {
      method: "POST",
    });
  },

  markAllNotificationsRead(): Promise<{ updated: number }> {
    return request<{ updated: number }>("/api/v1/notifications/read-all", {
      method: "POST",
    });
  },

  getNotificationStreamUrl(): string {
    return `${BASE_URL}/api/v1/notifications/stream`;
  },

  getPreferences(): Promise<UserPreferencesResponse> {
    return request<UserPreferencesResponse>("/api/v1/auth/preferences");
  },

  updatePreferences(preferences: Record<string, unknown>): Promise<UserPreferencesResponse> {
    return request<UserPreferencesResponse>("/api/v1/auth/preferences", {
      method: "PUT",
      body: JSON.stringify({ preferences }),
    });
  },

  getAnalyticsOverview(range: string = "24h", endpoint?: string): Promise<AnalyticsOverviewResponse> {
    return request<AnalyticsOverviewResponse>(
      `/api/v1/analytics/overview${toQueryString({ range, endpoint })}`
    );
  },

  compareEndpoints(endpoints: string[], range: string = "7d"): Promise<EndpointCompareResponse> {
    return request<EndpointCompareResponse>(
      `/api/v1/analytics/compare${toQueryString({ endpoints: endpoints.join(","), range })}`
    );
  },

  getAnomalyInsights(anomalyId: number): Promise<AnomalyInsightsResponse> {
    return request<AnomalyInsightsResponse>(`/api/v1/analytics/anomalies/${anomalyId}/insights`);
  },
};
