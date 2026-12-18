import { useEffect, useState, type FormEvent } from "react";
import { ChevronLeft, ChevronRight, Plus, RefreshCw, X } from "lucide-react";
import { HttpStatusBadge, MethodBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { ApiLogOut, LogIngestResponse } from "../types/api";

export function LogsPage() {
  const [items, setItems] = useState<ApiLogOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [endpoint, setEndpoint] = useState("");
  const [method, setMethod] = useState("");
  const [statusCode, setStatusCode] = useState("");
  const [anomalyFilter, setAnomalyFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Quick ingest modal state
  const [showIngest, setShowIngest] = useState(false);
  const [newMethod, setNewMethod] = useState("POST");
  const [newEndpoint, setNewEndpoint] = useState("/api/v1/users");
  const [newStatus, setNewStatus] = useState("500");
  const [newLatency, setNewLatency] = useState("4820");
  const [newPayloadSize, setNewPayloadSize] = useState("256");
  const [submitting, setSubmitting] = useState(false);
  const [ingestResult, setIngestResult] = useState<LogIngestResponse | null>(null);
  const [ingestError, setIngestError] = useState<string | null>(null);

  const loadLogs = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getLogs({
        endpoint: endpoint.trim() || undefined,
        method: method || undefined,
        status_code: statusCode ? Number(statusCode) : undefined,
        is_anomaly: anomalyFilter === "" ? undefined : anomalyFilter === "true",
        page: targetPage,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load logs.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadLogs(1);
  };

  const handleIngest = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setIngestError(null);
    setIngestResult(null);
    try {
      const res = await api.ingestLog({
        method: newMethod,
        endpoint: newEndpoint.trim(),
        status_code: Number(newStatus),
        latency_ms: Number(newLatency),
        payload_size_bytes: Number(newPayloadSize) || 0,
        request_timestamp: new Date().toISOString(),
      });
      setIngestResult(res);
      await loadLogs(1);
      setPage(1);
    } catch (err) {
      setIngestError(err instanceof Error ? err.message : "Failed to ingest log.");
    } finally {
      setSubmitting(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">API Logs</h1>
          <p className="text-sm text-slate-400">
            Browse ingested API request logs or submit a new log for live anomaly scoring.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setShowIngest(true);
            setIngestResult(null);
            setIngestError(null);
          }}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white"
        >
          <Plus className="h-4 w-4" />
          Ingest Log
        </button>
      </div>

      {/* Filters */}
      <form
        onSubmit={handleFilterSubmit}
        className="p-4 rounded-xl bg-slate-900 border border-slate-800 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3"
      >
        <input
          type="text"
          value={endpoint}
          onChange={(e) => setEndpoint(e.target.value)}
          placeholder="Endpoint (e.g. /api/v1/users)"
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
        <select
          value={method}
          onChange={(e) => setMethod(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
        >
          <option value="">All Methods</option>
          <option value="GET">GET</option>
          <option value="POST">POST</option>
          <option value="PUT">PUT</option>
          <option value="PATCH">PATCH</option>
          <option value="DELETE">DELETE</option>
        </select>
        <input
          type="number"
          min={100}
          max={599}
          value={statusCode}
          onChange={(e) => setStatusCode(e.target.value)}
          placeholder="Status Code (e.g. 500)"
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
        <select
          value={anomalyFilter}
          onChange={(e) => setAnomalyFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
        >
          <option value="">All Traffic</option>
          <option value="true">Anomalies Only</option>
          <option value="false">Normal Only</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-100 border border-slate-700"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Apply Filters
        </button>
      </form>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-400">Loading logs...</div>
        ) : items.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No API logs found matching the current filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase">
                <tr>
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3">Endpoint</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Latency</th>
                  <th className="px-4 py-3 text-right">Payload</th>
                  <th className="px-4 py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {items.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">#{log.id}</td>
                    <td className="px-4 py-3">
                      <MethodBadge method={log.method} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">{log.endpoint}</td>
                    <td className="px-4 py-3">
                      <HttpStatusBadge code={log.status_code} />
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {log.latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-400">
                      {log.payload_size_bytes.toLocaleString()} B
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {new Date(log.request_timestamp).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
          <span>
            Showing page {page} of {totalPages} ({total.toLocaleString()} total)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1 || loading}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              disabled={page >= totalPages || loading}
              onClick={() => setPage((p) => p + 1)}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
              aria-label="Next page"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Ingest Log Modal */}
      {showIngest && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-xl bg-slate-900 border border-slate-800 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-100">Submit API Log</h2>
              <button
                type="button"
                onClick={() => setShowIngest(false)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleIngest} className="space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Method</label>
                  <select
                    value={newMethod}
                    onChange={(e) => setNewMethod(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm"
                  >
                    <option value="GET">GET</option>
                    <option value="POST">POST</option>
                    <option value="PUT">PUT</option>
                    <option value="PATCH">PATCH</option>
                    <option value="DELETE">DELETE</option>
                  </select>
                </div>
                <div className="col-span-2">
                  <label className="block text-xs text-slate-400 mb-1">Endpoint</label>
                  <input
                    type="text"
                    required
                    value={newEndpoint}
                    onChange={(e) => setNewEndpoint(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Status Code</label>
                  <input
                    type="number"
                    min={100}
                    max={599}
                    required
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Latency (ms)</label>
                  <input
                    type="number"
                    min={0}
                    step="0.1"
                    required
                    value={newLatency}
                    onChange={(e) => setNewLatency(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Payload (B)</label>
                  <input
                    type="number"
                    min={0}
                    value={newPayloadSize}
                    onChange={(e) => setNewPayloadSize(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
              </div>

              {ingestError && (
                <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">
                  {ingestError}
                </div>
              )}

              {ingestResult && (
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                  <div>
                    Ingested <span className="font-mono text-indigo-300">log #{ingestResult.log_id}</span>
                  </div>
                  {ingestResult.anomaly && (
                    <div>
                      Anomaly:{" "}
                      <span className={ingestResult.anomaly.is_anomaly ? "text-rose-400 font-semibold" : "text-emerald-400"}>
                        {ingestResult.anomaly.is_anomaly ? "YES" : "NO"}
                      </span>{" "}
                      (score: {ingestResult.anomaly.score.toFixed(3)}, flags:{" "}
                      {ingestResult.anomaly.flags.join(", ") || "none"})
                    </div>
                  )}
                  {ingestResult.test_case_id && (
                    <div className="text-emerald-300">
                      Auto-generated test case #{ingestResult.test_case_id}
                    </div>
                  )}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowIngest(false)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm text-slate-200"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white disabled:opacity-50"
                >
                  {submitting ? "Submitting..." : "Submit Log"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
