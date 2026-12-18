import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, BrainCircuit, Percent, RefreshCw, ScrollText } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { ModelStatusResponse, StatsResponse } from "../types/api";

export function DashboardPage() {
  const { user, loading: authLoading } = useAuth();
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, m] = await Promise.all([api.getStats(), api.getModelStatus()]);
      setStats(s);
      setModelStatus(m);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard stats.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const onAnomaly = () => {
      loadData();
    };
    window.addEventListener("apiguard:anomaly", onAnomaly);
    return () => window.removeEventListener("apiguard:anomaly", onAnomaly);
  }, []);

  const hourlyData = Array.from({ length: 24 }, (_, hour) => ({
    hour: `${hour.toString().padStart(2, "0")}:00`,
    anomalies: stats?.anomalies_by_hour?.[String(hour)] ?? 0,
  }));

  const flagData = Object.entries(stats?.flag_distribution ?? {})
    .map(([flag, count]) => ({ flag, count }))
    .sort((a, b) => b.count - a.count);

  const displayName = user?.full_name?.trim() || user?.email || "";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          {authLoading ? (
            <p className="text-sm text-slate-500 mb-1">Loading profile...</p>
          ) : displayName ? (
            <p className="text-sm font-medium text-indigo-300 mb-1">
              Welcome back, {displayName}!
            </p>
          ) : null}
          <h1 className="text-2xl font-bold text-slate-100">Overview Dashboard</h1>
          <p className="text-sm text-slate-400">
            Real-time API traffic health, anomaly distribution, and ML scoring status.
          </p>
        </div>
        <button
          type="button"
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-200 border border-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Total API Logs</span>
            <ScrollText className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-100">
            {loading ? "—" : (stats?.total_logs ?? 0).toLocaleString()}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Total Anomalies</span>
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-rose-400">
            {loading ? "—" : (stats?.total_anomalies ?? 0).toLocaleString()}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Anomaly Rate</span>
            <Percent className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-amber-300">
            {loading ? "—" : `${((stats?.anomaly_rate ?? 0) * 100).toFixed(2)}%`}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>ML Model</span>
            <BrainCircuit className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-lg font-semibold text-slate-100 truncate">
            {loading
              ? "—"
              : modelStatus?.training_status === "training"
                ? "Training..."
                : modelStatus?.training_status === "failed"
                  ? "Training Failed"
                  : modelStatus?.loaded
                    ? modelStatus.model_version ?? "Loaded"
                    : "Cold Start (Rule-Based)"}
          </div>
          <div className="text-xs text-slate-400 mt-1 truncate">
            {modelStatus?.training_status === "training"
              ? "Background Isolation Forest training in progress"
              : modelStatus?.training_status === "failed"
                ? modelStatus.loaded
                  ? `Retrain failed; using ${modelStatus.model_version}`
                  : modelStatus.last_error ?? "Training failed"
                : modelStatus?.loaded
                  ? `${modelStatus.n_estimators ?? 200} trees · ${((modelStatus.contamination ?? 0.05) * 100).toFixed(1)}% contamination`
                  : `${modelStatus?.eligible_logs ?? 0} / ${modelStatus?.next_train_at ?? 500} logs until auto-train`}
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-base font-semibold text-slate-100 mb-4">Anomalies by Hour (UTC)</h2>
          {stats && stats.total_anomalies === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-500">
              No anomalies recorded yet.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={hourlyData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="hour" stroke="#94a3b8" fontSize={11} interval={3} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      color: "#f1f5f9",
                    }}
                  />
                  <Bar dataKey="anomalies" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-base font-semibold text-slate-100 mb-4">Flag Distribution</h2>
          {flagData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-500">
              No anomaly flags recorded yet.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={flagData} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <YAxis type="category" dataKey="flag" stroke="#94a3b8" fontSize={11} width={140} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      color: "#f1f5f9",
                    }}
                  />
                  <Bar dataKey="count" fill="#f43f5e" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Top Flagged Endpoints */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h2 className="text-base font-semibold text-slate-100">Top Flagged Endpoints</h2>
        </div>
        {!stats || stats.top_flagged_endpoints.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No flagged endpoints yet. Ingest logs or run the seed script to populate traffic.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase">
                <tr>
                  <th className="px-5 py-3">Endpoint</th>
                  <th className="px-5 py-3 text-right">Anomaly Count</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {stats.top_flagged_endpoints.map((ep) => (
                  <tr key={ep.endpoint} className="hover:bg-slate-800/40">
                    <td className="px-5 py-3 font-mono text-slate-200">{ep.endpoint}</td>
                    <td className="px-5 py-3 text-right font-semibold text-rose-400">
                      {ep.anomaly_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
