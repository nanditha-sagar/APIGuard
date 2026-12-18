import { useEffect, useRef, useState } from "react";
import { Bell, CheckCheck, Settings, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type {
  NotificationCategory,
  NotificationOut,
  NotificationPreferences,
} from "../types/api";

const CATEGORIES: NotificationCategory[] = [
  "High Latency",
  "Server Errors",
  "Suspicious Requests",
  "Payload Anomalies",
];

const DEFAULT_PREFS: NotificationPreferences = {
  enabled: true,
  min_score: 0.0,
  categories: {
    "High Latency": true,
    "Server Errors": true,
    "Suspicious Requests": true,
    "Payload Anomalies": true,
  },
};

export function NotificationCenter() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"feed" | "prefs">("feed");
  const [items, setItems] = useState<NotificationOut[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [toast, setToast] = useState<NotificationOut | null>(null);
  const [prefs, setPrefs] = useState<NotificationPreferences>(DEFAULT_PREFS);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefsSaved, setPrefsSaved] = useState(false);
  const panelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;

    const loadInitial = async () => {
      try {
        const [notifRes, prefRes] = await Promise.all([
          api.getNotifications({ page: 1, page_size: 20 }),
          api.getPreferences(),
        ]);
        if (!active) return;
        setItems(notifRes.items);
        setUnreadCount(notifRes.unread_count);
        const saved = prefRes.preferences?.notifications;
        if (saved) {
          setPrefs({
            enabled: saved.enabled ?? true,
            min_score: saved.min_score ?? 0.0,
            categories: { ...DEFAULT_PREFS.categories, ...(saved.categories ?? {}) },
          });
        }
      } catch {
        // fail quietly in header
      }
    };
    loadInitial();

    let source: EventSource | null = null;
    if (typeof EventSource !== "undefined") {
      source = new EventSource(api.getNotificationStreamUrl(), { withCredentials: true });
      source.addEventListener("anomaly", (ev: MessageEvent) => {
        try {
          const incoming = JSON.parse(ev.data) as NotificationOut;
          setItems((prev) => {
            if (prev.some((n) => n.id === incoming.id)) return prev;
            return [incoming, ...prev].slice(0, 30);
          });
          setUnreadCount((c) => c + 1);
          setToast(incoming);
          window.dispatchEvent(new CustomEvent("apiguard:anomaly", { detail: incoming }));
        } catch {
          // ignore malformed SSE payload
        }
      });
    }

    return () => {
      active = false;
      source?.close();
    };
  }, [user]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  const handleMarkRead = async (n: NotificationOut) => {
    if (n.is_read) return;
    try {
      const updated = await api.markNotificationRead(n.id);
      setItems((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // ignore
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.markAllNotificationsRead();
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch {
      // ignore
    }
  };

  const handleSavePrefs = async () => {
    setSavingPrefs(true);
    setPrefsSaved(false);
    try {
      await api.updatePreferences({ notifications: prefs });
      setPrefsSaved(true);
      setTimeout(() => setPrefsSaved(false), 2000);
    } finally {
      setSavingPrefs(false);
    }
  };

  if (!user) return null;

  return (
    <div className="relative" ref={panelRef}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-label="Open notifications"
        className="relative p-2 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-slate-300 border border-slate-700"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span
            data-testid="unread-badge"
            className="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {/* Live Toast */}
      {toast && !open && (
        <div className="fixed bottom-4 right-4 z-50 max-w-sm rounded-xl bg-slate-900 border border-rose-500/40 shadow-xl p-3.5 text-xs space-y-1">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-rose-300">{toast.category}</span>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="text-slate-400 hover:text-slate-200"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="font-medium text-slate-100">{toast.title}</div>
          <div className="text-slate-400">{toast.message}</div>
        </div>
      )}

      {/* Dropdown Panel */}
      {open && (
        <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-xl bg-slate-900 border border-slate-800 shadow-2xl z-50 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setTab("feed")}
                className={`text-xs font-semibold px-2 py-1 rounded ${
                  tab === "feed" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Notifications ({unreadCount})
              </button>
              <button
                type="button"
                onClick={() => setTab("prefs")}
                aria-label="Notification preferences"
                className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-1 rounded ${
                  tab === "prefs" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Settings className="h-3 w-3" />
                Preferences
              </button>
            </div>
            {tab === "feed" && unreadCount > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="inline-flex items-center gap-1 text-[11px] text-indigo-400 hover:text-indigo-300"
              >
                <CheckCheck className="h-3.5 w-3.5" />
                Mark all read
              </button>
            )}
          </div>

          {tab === "feed" ? (
            <div className="max-h-96 overflow-y-auto divide-y divide-slate-800">
              {items.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500">
                  No anomaly notifications yet.
                </div>
              ) : (
                items.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => handleMarkRead(n)}
                    className={`w-full text-left p-3.5 hover:bg-slate-800/50 transition-colors space-y-1 ${
                      n.is_read ? "opacity-70" : "bg-indigo-500/5"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold text-indigo-300">{n.category}</span>
                      {!n.is_read && <span className="h-2 w-2 rounded-full bg-rose-400" />}
                    </div>
                    <div className="text-xs font-medium text-slate-100">{n.title}</div>
                    <div className="text-[11px] text-slate-400">{n.message}</div>
                    <div className="text-[10px] text-slate-500">
                      {new Date(n.created_at).toLocaleString()}
                    </div>
                  </button>
                ))
              )}
            </div>
          ) : (
            <div className="p-4 space-y-3 text-xs">
              <label className="flex items-center justify-between text-slate-200 cursor-pointer">
                <span>Enable real-time notifications</span>
                <input
                  type="checkbox"
                  checked={prefs.enabled}
                  onChange={(e) => setPrefs((p) => ({ ...p, enabled: e.target.checked }))}
                />
              </label>

              <div>
                <label className="block text-slate-400 mb-1">
                  Minimum Anomaly Score ({prefs.min_score.toFixed(2)})
                </label>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={prefs.min_score}
                  onChange={(e) =>
                    setPrefs((p) => ({ ...p, min_score: Number(e.target.value) }))
                  }
                  className="w-full"
                />
              </div>

              <div className="space-y-1.5 pt-1 border-t border-slate-800">
                <div className="text-slate-400 font-medium">Categories</div>
                {CATEGORIES.map((cat) => (
                  <label
                    key={cat}
                    className="flex items-center justify-between text-slate-300 cursor-pointer"
                  >
                    <span>{cat}</span>
                    <input
                      type="checkbox"
                      checked={prefs.categories[cat]}
                      onChange={(e) =>
                        setPrefs((p) => ({
                          ...p,
                          categories: { ...p.categories, [cat]: e.target.checked },
                        }))
                      }
                    />
                  </label>
                ))}
              </div>

              <div className="flex items-center justify-between pt-2">
                {prefsSaved ? (
                  <span className="text-emerald-400">Preferences saved</span>
                ) : (
                  <span />
                )}
                <button
                  type="button"
                  disabled={savingPrefs}
                  onClick={handleSavePrefs}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium disabled:opacity-50"
                >
                  {savingPrefs ? "Saving..." : "Save Preferences"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
