import { useEffect, useState, type FormEvent } from "react";
import { ChevronLeft, ChevronRight, FilePlus2, RefreshCw, Sparkles } from "lucide-react";
import { FlagChip, HttpStatusBadge, MethodBadge, PriorityBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { AnomalyDetail, AnomalyInsightsResponse, AnomalyOut } from "../types/api";

export function AnomaliesPage() {
  const [items, setItems] = useState<AnomalyOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [flagFilter, setFlagFilter] = useState("");
  const [endpointFilter, setEndpointFilter] = useState("");
  const [minScore, setMinScore] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<AnomalyDetail | null>(null);
  const [insights, setInsights] = useState<AnomalyInsightsResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [generating, setGenerating] = useState(false);

  const loadAnomalies = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAnomalies({
        flag: flagFilter.trim() || undefined,
        endpoint: endpointFilter.trim() || undefined,
        min_score: minScore ? Number(minScore) : undefined,
        page: targetPage,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load anomalies.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnomalies(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const handleSelectAnomaly = async (id: number) => {
    setDetailLoading(true);
    setInsights(null);
    try {
      const [detail, insightData] = await Promise.all([
        api.getAnomalyDetail(id),
        api.getAnomalyInsights(id),
      ]);
      setSelected(detail);
      setInsights(insightData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load anomaly details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const handleGenerateTestCase = async (anomalyId: number) => {
    setGenerating(true);
    try {
      await api.generateTestCase(anomalyId);
      const updated = await api.getAnomalyDetail(anomalyId);
      setSelected(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate test case.");
    } finally {
      setGenerating(false);
    }
  };

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadAnomalies(1);
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Detected Anomalies</h1>
        <p className="text-sm text-slate-400">
          Anomalies ordered by score descending. Click any row to inspect details and generate test cases.
        </p>
      </div>

      <form
        onSubmit={handleFilterSubmit}
        className="p-4 rounded-xl bg-slate-900 border border-slate-800 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
      >
        <input
          type="text"
          value={flagFilter}
          onChange={(e) => setFlagFilter(e.target.value)}
          placeholder="Flag (e.g. 5xx_status)"
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
        <input
          type="text"
          value={endpointFilter}
          onChange={(e) => setEndpointFilter(e.target.value)}
          placeholder="Endpoint (e.g. /api/v1/orders)"
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
        <input
          type="number"
          min={0}
          max={1}
          step="0.05"
          value={minScore}
          onChange={(e) => setMinScore(e.target.value)}
          placeholder="Min score (0.0 - 1.0)"
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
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

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* List */}
        <div className="lg:col-span-2 rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-sm text-slate-400">Loading anomalies...</div>
          ) : items.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No anomalies found matching the current filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase">
                  <tr>
                    <th className="px-4 py-3">ID</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3">Request</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Flags</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {items.map((a) => (
                    <tr
                      key={a.id}
                      onClick={() => handleSelectAnomaly(a.id)}
                      className={`cursor-pointer transition-colors ${
                        selected?.id === a.id ? "bg-indigo-500/10" : "hover:bg-slate-800/40"
                      }`}
                    >
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-indigo-300">
                        #{a.id}
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-mono font-bold text-rose-400">
                          {a.score.toFixed(2)}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {a.log ? (
                          <div className="flex items-center gap-2">
                            <MethodBadge method={a.log.method} />
                            <span className="font-mono text-xs text-slate-200">{a.log.endpoint}</span>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-500">Log #{a.log_id}</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {a.log ? <HttpStatusBadge code={a.log.status_code} /> : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {a.flags.map((f) => (
                            <FlagChip key={f} flag={f} />
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="px-4 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <span>
              Page {page} of {totalPages} ({total.toLocaleString()} anomalies)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1 || loading}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                type="button"
                disabled={page >= totalPages || loading}
                onClick={() => setPage((p) => p + 1)}
                className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>

        {/* Detail Drawer */}
        <div className="rounded-xl bg-slate-900 border border-slate-800 p-5 h-fit">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-400" />
              Anomaly Details
            </h2>
            {selected && (
              <span className="px-2.5 py-0.5 rounded-md bg-indigo-500/15 border border-indigo-500/30 font-mono text-xs font-semibold text-indigo-300">
                #{selected.id}
              </span>
            )}
          </div>

          {detailLoading ? (
            <div className="text-sm text-slate-400 py-8 text-center">Loading details...</div>
          ) : !selected ? (
            <div className="text-sm text-slate-500 py-8 text-center">
              Select an anomaly from the table to view log details and generated test cases.
            </div>
          ) : (
            <div className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-2 p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs">
                <div>
                  <div className="text-slate-500">Anomaly ID</div>
                  <div className="font-mono text-slate-200">#{selected.id}</div>
                </div>
                <div>
                  <div className="text-slate-500">Score</div>
                  <div className="font-mono font-bold text-rose-400">{selected.score.toFixed(3)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Model Version</div>
                  <div className="font-mono text-slate-300 truncate">
                    {selected.model_version ?? "Rule-only"}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Latency</div>
                  <div className="font-mono text-slate-200">
                    {selected.log ? `${selected.log.latency_ms.toFixed(1)} ms` : "—"}
                  </div>
                </div>
              </div>

              <div>
                <div className="text-xs text-slate-400 mb-1.5">Detection Flags</div>
                <div className="flex flex-wrap gap-1.5">
                  {selected.flags.map((f) => (
                    <FlagChip key={f} flag={f} />
                  ))}
                </div>
              </div>

              {insights && (
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2.5 text-xs">
                  <div className="font-semibold text-indigo-300">Explainable Insights</div>
                  <p className="text-slate-300">{insights.summary}</p>
                  <div className="space-y-2">
                    {insights.feature_contributions.slice(0, 4).map((fc) => (
                      <div key={fc.feature} className="space-y-1">
                        <div className="flex justify-between text-[11px]">
                          <span className="text-slate-300">{fc.label}</span>
                          <span className="font-mono text-slate-400">
                            {(fc.contribution_score * 100).toFixed(0)}%
                          </span>
                        </div>
                        <div className="w-full h-1.5 rounded-full bg-slate-900 overflow-hidden">
                          <div
                            className="h-full bg-rose-500"
                            style={{ width: `${Math.min(100, fc.contribution_score * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {selected.log && (
                <div>
                  <div className="text-xs text-slate-400 mb-1.5">Request Context</div>
                  <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1 font-mono text-slate-300">
                    <div>
                      {selected.log.method} {selected.log.endpoint} ({selected.log.status_code})
                    </div>
                    <div>Payload: {selected.log.payload_size_bytes} B</div>
                    <div>Timestamp: {new Date(selected.log.request_timestamp).toLocaleString()}</div>
                  </div>
                </div>
              )}

              <div className="pt-2 border-t border-slate-800 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-300">
                    Test Cases ({selected.test_cases.length})
                  </span>
                  <button
                    type="button"
                    disabled={generating}
                    onClick={() => handleGenerateTestCase(selected.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white disabled:opacity-50"
                  >
                    <FilePlus2 className="h-3.5 w-3.5" />
                    {generating ? "Generating..." : "Generate Test Case"}
                  </button>
                </div>

                {selected.test_cases.map((tc) => (
                  <div
                    key={tc.id}
                    className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-100">{tc.title}</span>
                      <PriorityBadge priority={tc.priority} />
                    </div>
                    <div className="text-slate-400">
                      Type: <span className="text-indigo-300">{tc.test_type}</span> · Status:{" "}
                      {tc.status}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
