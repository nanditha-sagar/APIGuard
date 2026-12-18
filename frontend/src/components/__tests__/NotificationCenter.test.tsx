import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { NotificationCenter } from "../NotificationCenter";
import * as AuthContextModule from "../../context/AuthContext";
import { api } from "../../services/api";

class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  withCredentials?: boolean;
  listeners: Record<string, ((ev: MessageEvent) => void)[]> = {};
  closed = false;

  constructor(url: string, init?: EventSourceInit) {
    this.url = url;
    this.withCredentials = init?.withCredentials;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, cb: (ev: MessageEvent) => void) {
    this.listeners[type] = this.listeners[type] ?? [];
    this.listeners[type].push(cb);
  }

  emit(type: string, data: unknown) {
    const ev = { data: JSON.stringify(data) } as MessageEvent;
    for (const cb of this.listeners[type] ?? []) {
      cb(ev);
    }
  }

  close() {
    this.closed = true;
  }
}

describe("NotificationCenter", () => {
  beforeEach(() => {
    MockEventSource.instances = [];
    vi.stubGlobal("EventSource", MockEventSource);
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      user: {
        id: 1,
        full_name: "Alice",
        email: "alice@example.com",
        is_active: true,
        created_at: "2025-01-15T00:00:00Z",
        updated_at: "2025-01-15T00:00:00Z",
      },
      loading: false,
      login: vi.fn(),
      signup: vi.fn(),
      logout: vi.fn(),
      refreshUser: vi.fn(),
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("loads notifications, receives SSE anomaly events, and marks as read", async () => {
    vi.spyOn(api, "getNotifications").mockResolvedValue({
      page: 1,
      page_size: 20,
      total: 1,
      unread_count: 1,
      items: [
        {
          id: 10,
          anomaly_id: 50,
          category: "Server Errors",
          title: "Server Errors: POST /api/v1/orders",
          message: "500 error detected",
          is_read: false,
          created_at: "2025-01-15T12:00:00Z",
          read_at: null,
        },
      ],
    });
    vi.spyOn(api, "getPreferences").mockResolvedValue({
      user_id: 1,
      preferences: {},
      updated_at: "2025-01-15T12:00:00Z",
    });
    const markReadSpy = vi.spyOn(api, "markNotificationRead").mockResolvedValue({
      id: 10,
      anomaly_id: 50,
      category: "Server Errors",
      title: "Server Errors: POST /api/v1/orders",
      message: "500 error detected",
      is_read: true,
      created_at: "2025-01-15T12:00:00Z",
      read_at: "2025-01-15T12:05:00Z",
    });

    render(<NotificationCenter />);

    // Initial unread badge = 1
    expect(await screen.findByTestId("unread-badge")).toHaveTextContent("1");

    // SSE connected with credentials: true
    expect(MockEventSource.instances).toHaveLength(1);
    expect(MockEventSource.instances[0].withCredentials).toBe(true);

    // Emit live SSE anomaly event -> unread count becomes 2
    act(() => {
      MockEventSource.instances[0].emit("anomaly", {
        id: 11,
        anomaly_id: 51,
        category: "High Latency",
        title: "High Latency: GET /api/v1/products",
        message: "Latency 12000ms",
        is_read: false,
        created_at: "2025-01-15T12:01:00Z",
        read_at: null,
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId("unread-badge")).toHaveTextContent("2");
    });

    // Open dropdown and mark first notification read
    fireEvent.click(screen.getByLabelText("Open notifications"));
    fireEvent.click(screen.getByText("Server Errors: POST /api/v1/orders"));

    await waitFor(() => {
      expect(markReadSpy).toHaveBeenCalledWith(10);
      expect(screen.getByTestId("unread-badge")).toHaveTextContent("1");
    });
  });

  it("does not render or open SSE when unauthenticated", () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      user: null,
      loading: false,
      login: vi.fn(),
      signup: vi.fn(),
      logout: vi.fn(),
      refreshUser: vi.fn(),
    });

    const { container } = render(<NotificationCenter />);
    expect(container.firstChild).toBeNull();
    expect(MockEventSource.instances).toHaveLength(0);
  });
});
