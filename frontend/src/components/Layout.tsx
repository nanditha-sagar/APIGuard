import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BrainCircuit,
  FileCode2,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  ScrollText,
  ShieldCheck,
  UserCircle2,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { HealthResponse, ModelStatusResponse } from "../types/api";
import { NotificationCenter } from "./NotificationCenter";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/logs", label: "API Logs", icon: ScrollText },
  { to: "/anomalies", label: "Anomalies", icon: AlertTriangle },
  { to: "/test-cases", label: "Test Cases", icon: FileCode2 },
  { to: "/model", label: "ML Model", icon: BrainCircuit },
  { to: "/api-keys", label: "API Keys", icon: KeyRound },
];

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [userModelStatus, setUserModelStatus] = useState<ModelStatusResponse | null>(null);
  const [healthErr, setHealthErr] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [h, m] = await Promise.all([
          api.getHealth(),
          user ? api.getModelStatus() : Promise.resolve(null),
        ]);
        if (active) {
          setHealth(h);
          setUserModelStatus(m);
          setHealthErr(false);
        }
      } catch {
        if (active) setHealthErr(true);
      }
    };
    load();
    const timer = setInterval(load, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user]);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 border-r border-slate-800 transform transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-indigo-500/20 border border-indigo-500/40 flex items-center justify-center text-indigo-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="font-bold tracking-tight text-slate-100">APIGuard</div>
              <div className="text-[11px] text-slate-400">Anomaly & Test Assistant</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden text-slate-400 hover:text-slate-200"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="p-3 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/70"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 px-4 sm:px-6 bg-slate-900/70 backdrop-blur border-b border-slate-800 flex items-center justify-between sticky top-0 z-30">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="lg:hidden p-2 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="hidden lg:flex items-center gap-2 text-xs text-slate-400">
            <Activity className="h-4 w-4 text-indigo-400" />
            <span>Backend: {import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"}</span>
          </div>

          <div className="flex items-center gap-2 text-xs">
            {healthErr ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">
                <span className="h-2 w-2 rounded-full bg-rose-400" />
                API Offline
              </span>
            ) : health ? (
              <>
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                    health.db === "ok"
                      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                      : "bg-rose-500/15 text-rose-300 border-rose-500/30"
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      health.db === "ok" ? "bg-emerald-400" : "bg-rose-400"
                    }`}
                  />
                  DB: {health.db}
                </span>
                {(() => {
                  const tStatus = userModelStatus?.training_status;
                  const isLoaded = userModelStatus?.loaded ?? false;
                  if (tStatus === "training") {
                    return (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border bg-sky-500/15 text-sky-300 border-sky-500/30">
                        <span className="h-2 w-2 rounded-full bg-sky-400 animate-pulse" />
                        Model: Training
                      </span>
                    );
                  }
                  if (tStatus === "failed") {
                    return (
                      <span
                        title={userModelStatus?.last_error ?? "Training failed"}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border bg-rose-500/15 text-rose-300 border-rose-500/30"
                      >
                        Model: Training Failed
                      </span>
                    );
                  }
                  return (
                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                        isLoaded
                          ? "bg-indigo-500/15 text-indigo-300 border-indigo-500/30"
                          : "bg-amber-500/15 text-amber-300 border-amber-500/30"
                      }`}
                    >
                      Model: {isLoaded ? "Loaded" : "Cold Start"}
                    </span>
                  );
                })()}
              </>
            ) : (
              <span className="px-2.5 py-1 rounded-full bg-slate-800 text-slate-400">
                Checking health...
              </span>
            )}

            {user && <NotificationCenter />}

            {user && (
              <div className="flex items-center gap-2 pl-2 ml-1 border-l border-slate-800">
                <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-slate-300">
                  <UserCircle2 className="h-4 w-4 text-indigo-400" />
                  <span className="max-w-[140px] truncate">{user.full_name || user.email}</span>
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 border border-slate-700"
                  title="Log out"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Logout</span>
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
