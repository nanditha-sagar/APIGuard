import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { AnalyticsPage } from "../AnalyticsPage";
import { api } from "../../services/api";

describe("AnalyticsPage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      }
    );
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders empty state when user has zero requests", async () => {
    vi.spyOn(api, "getAnalyticsOverview").mockResolvedValue({
      range: "24h",
      total_requests: 0,
      total_errors: 0,
      error_rate: 0,
      avg_latency_ms: 0,
      p95_latency_ms: 0,
      p99_latency_ms: 0,
      status_distribution: { groups: { "2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0 }, by_code: {} },
      endpoints: [],
      slowest_endpoints: [],
      failing_endpoints: [],
      timeseries: [],
    });

    render(<AnalyticsPage />);
    expect(await screen.findByText("No requests in this time window.")).toBeInTheDocument();
    expect(screen.getByText("0.00%")).toBeInTheDocument();
  });

  it("loads endpoint percentiles and switches time-range filters", async () => {
    const spy = vi.spyOn(api, "getAnalyticsOverview").mockResolvedValue({
      range: "24h",
      total_requests: 10,
      total_errors: 2,
      error_rate: 0.2,
      avg_latency_ms: 320.5,
      p95_latency_ms: 1200.0,
      p99_latency_ms: 1500.0,
      status_distribution: { groups: { "2xx": 8, "3xx": 0, "4xx": 1, "5xx": 1 }, by_code: { "200": 8, "400": 1, "500": 1 } },
      endpoints: [
        {
          endpoint: "/api/v1/orders",
          method: "POST",
          request_count: 10,
          avg_latency_ms: 320.5,
          median_latency_ms: 250.0,
          p95_latency_ms: 1200.0,
          p99_latency_ms: 1500.0,
          error_count: 2,
          error_rate: 0.2,
          anomaly_count: 2,
        },
      ],
      slowest_endpoints: [],
      failing_endpoints: [],
      timeseries: [
        {
          bucket: "2025-01-15 14:00",
          request_count: 10,
          avg_latency_ms: 320.5,
          error_count: 2,
          anomaly_count: 2,
        },
      ],
    });

    render(<AnalyticsPage />);
    expect((await screen.findAllByText("1500.0 ms")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("/api/v1/orders")).toBeInTheDocument();

    fireEvent.click(screen.getByText("7 Days"));
    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith("7d");
    });
  });
});
