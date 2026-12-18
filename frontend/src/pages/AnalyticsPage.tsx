import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, AlertOctagon, Clock, GitCompare, RefreshCw } from "lucide-react";
import { MethodBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { AnalyticsOverviewResponse, EndpointCompareResponse } from "../types/api";

const TIME_RANGES = [
  { value: "1h", label: "1 Hour" },
  { value: "24h", label: "24 Hours" },
  { value: "7d", label: "7 Days" },
  { value: "30d", label: "30 Days" },
];

const COMPARE_COLORS = ["#6366f1", "#10b981", "#f59e0b", "#f43f5e", "#06b6d4"];

export function AnalyticsPage() {
  const [range, setRange] = useState("24h");
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedEndpoints, setSelectedEndpoints] = useState<string[]>([]);
  const [comparison, setComparison] = useState<EndpointCompareResponse | null>(null);
  const [comparing, setComparing] = useState(false);

  const loadOverview = async (targetRange = range) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getAnalyticsOverview(targetRange);
      setOverview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview(range);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [range]);

  const toggleCompareEndpoint = (ep: string) => {
    setSelectedEndpoints((prev) =>
      prev.includes(ep) ? prev.filter((item) => item !== ep) : [...prev, ep].slice(0, 5)
    );
  };

  const handleCompare = async () => {
    if (selectedEndpoints.length === 0) return;
    setComparing(true);
    try {
      const res = await api.compareEndpoints(selectedEndpoints, range);
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare endpoints.");
    } finally {
      setComparing(false);
    }
  };

  const statusChartData = Object.entries(overview?.status_distribution.groups ?? {}).map(
    ([group, count]) => ({ group, count })
  );

  // Merge comparison series by bucket for Recharts LineChart
  const compareChartData: Array<Record<string, string | number>> = [];
  if (comparison && comparison.series.length > 0) {
    const bucketMap = new Map<string, Record<string, string | number>>();
    for (const s of comparison.series) {
      for (const pt of s.timeseries) {
        const entry = bucketMap.get(pt.bucket) ?? { bucket: pt.bucket };
        entry[s.endpoint] = pt.avg_latency_ms;
        bucketMap.set(pt.bucket, entry);
      }
    }
    for (const key of Array.from(bucketMap.keys()).sort()) {
      compareChartData.push(bucketMap.get(key)!);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">API Performance Analytics</h1>
          <p className="text-sm text-slate-400">
            Latency percentiles (P50 / P95 / P99), status distributions, and historical endpoint trends.
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="inline-flex rounded-lg bg-slate-900 border border-slate-800 p-0.5 text-xs">
            {TIME_RANGES.map((tr) => (
              <button
                key={tr.value}
                type="button"
                onClick={() => setRange(tr.value)}
                className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
                  range === tr.value
                    ? "bg-indigo-600 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {tr.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => loadOverview(range)}
            disabled={loading}
            className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 disabled:opacity-50"
            aria-label="Refresh analytics"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Requests ({range})</span>
            <Activity className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-100">
            {loading ? "—" : (overview?.total_requests ?? 0).toLocaleString()}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Error Rate (4xx + 5xx)</span>
            <AlertOctagon className="h-4 w-4 text-rose-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-rose-400">
            {loading ? "—" : `${((overview?.error_rate ?? 0) * 100).toFixed(2)}%`}
          </div>
          <div className="text-xs text-slate-500 mt-1">
            {overview?.total_errors ?? 0} error responses
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>Avg / P95 Latency</span>
            <Clock className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-100">
            {loading
              ? "—"
              : `${(overview?.avg_latency_ms ?? 0).toFixed(1)} / ${(overview?.p95_latency_ms ?? 0).toFixed(1)} ms`}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400 text-sm">
            <span>P99 Latency</span>
            <Clock className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-3xl font-bold text-amber-300">
            {loading ? "—" : `${(overview?.p99_latency_ms ?? 0).toFixed(1)} ms`}
          </div>
        </div>
      </div>

      {/* Time-Series & Status Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-base font-semibold text-slate-100 mb-4">Request & Anomaly Trend</h2>
          {!overview || overview.timeseries.length === 0 ? (
            <div className="h-60 flex items-center justify-center text-sm text-slate-500">
              No requests in this time window.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={overview.timeseries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155" }} />
                  <Legend />
                  <Bar dataKey="request_count" name="Requests" fill="#6366f1" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="anomaly_count" name="Anomalies" fill="#f43f5e" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-base font-semibold text-slate-100 mb-4">Average Latency Trend (ms)</h2>
          {!overview || overview.timeseries.length === 0 ? (
            <div className="h-60 flex items-center justify-center text-sm text-slate-500">
              No latency data in this time window.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={overview.timeseries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155" }} />
                  <Line
                    type="monotone"
                    dataKey="avg_latency_ms"
                    name="Avg Latency (ms)"
                    stroke="#10b981"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-base font-semibold text-slate-100 mb-4">HTTP Status Distribution</h2>
          {!overview || overview.total_requests === 0 ? (
            <div className="h-60 flex items-center justify-center text-sm text-slate-500">
              No status code data in this time window.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={statusChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="group" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155" }} />
                  <Bar dataKey="count" name="Responses" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Slowest & Failing Endpoints */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-800 font-semibold text-sm text-slate-100">
            Slowest Endpoints (by P95)
          </div>
          {!overview || overview.slowest_endpoints.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">No endpoints recorded yet.</div>
          ) : (
            <div className="divide-y divide-slate-800 text-xs">
              {overview.slowest_endpoints.map((ep) => (
                <div key={`${ep.method}:${ep.endpoint}`} className="px-5 py-3 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <MethodBadge method={ep.method} />
                    <span className="font-mono text-slate-200">{ep.endpoint}</span>
                  </div>
                  <span className="font-mono text-amber-300 font-semibold">
                    P95: {ep.p95_latency_ms.toFixed(1)} ms
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-800 font-semibold text-sm text-slate-100">
            Frequently Failing Endpoints
          </div>
          {!overview || overview.failing_endpoints.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">No failing endpoints in this window.</div>
          ) : (
            <div className="divide-y divide-slate-800 text-xs">
              {overview.failing_endpoints.map((ep) => (
                <div key={`${ep.method}:${ep.endpoint}`} className="px-5 py-3 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <MethodBadge method={ep.method} />
                    <span className="font-mono text-slate-200">{ep.endpoint}</span>
                  </div>
                  <span className="font-mono text-rose-400 font-semibold">
                    {(ep.error_rate * 100).toFixed(1)}% ({ep.error_count} errors)
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Endpoint Performance Table + Comparison */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Endpoint Performance Breakdown</h2>
            <p className="text-xs text-slate-400">
              Select up to 5 endpoints to compare historical latency trends.
            </p>
          </div>
          <button
            type="button"
            disabled={selectedEndpoints.length === 0 || comparing}
            onClick={handleCompare}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white disabled:opacity-40"
          >
            <GitCompare className="h-3.5 w-3.5" />
            {comparing ? "Comparing..." : `Compare (${selectedEndpoints.length})`}
          </button>
        </div>

        {!overview || overview.endpoints.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No endpoint metrics available for the selected time range.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase">
                <tr>
                  <th className="px-4 py-3">Compare</th>
                  <th className="px-4 py-3">Endpoint</th>
                  <th className="px-4 py-3 text-right">Requests</th>
                  <th className="px-4 py-3 text-right">Avg</th>
                  <th className="px-4 py-3 text-right">P50</th>
                  <th className="px-4 py-3 text-right">P95</th>
                  <th className="px-4 py-3 text-right">P99</th>
                  <th className="px-4 py-3 text-right">Error Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {overview.endpoints.map((ep) => (
                  <tr key={`${ep.method}:${ep.endpoint}`} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={selectedEndpoints.includes(ep.endpoint)}
                        onChange={() => toggleCompareEndpoint(ep.endpoint)}
                      />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <MethodBadge method={ep.method} />
                        <span className="font-mono text-xs text-slate-200">{ep.endpoint}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-200">{ep.request_count}</td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {ep.avg_latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {ep.median_latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-amber-300">
                      {ep.p95_latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-rose-300">
                      {ep.p99_latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {(ep.error_rate * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Comparison Chart */}
      {comparison && compareChartData.length > 0 && (
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800 space-y-4">
          <h2 className="text-base font-semibold text-slate-100">
            Endpoint Latency Comparison ({comparison.range})
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={compareChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={10} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155" }} />
                <Legend />
                {comparison.series.map((s, idx) => (
                  <Line
                    key={s.endpoint}
                    type="monotone"
                    dataKey={s.endpoint}
                    stroke={COMPARE_COLORS[idx % COMPARE_COLORS.length]}
                    strokeWidth={2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
