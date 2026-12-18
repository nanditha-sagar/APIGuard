import { useEffect, useState, type FormEvent } from "react";
import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { MethodBadge, PriorityBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { TestCaseOut } from "../types/api";

export function TestCasesPage() {
  const [items, setItems] = useState<TestCaseOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [statusFilter, setStatusFilter] = useState("");
  const [priority, setPriority] = useState("");
  const [testType, setTestType] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTestCases = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTestCases({
        status: statusFilter || undefined,
        priority: priority || undefined,
        test_type: testType || undefined,
        page: targetPage,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load test cases.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTestCases(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadTestCases(1);
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Generated Test Cases</h1>
        <p className="text-sm text-slate-400">
          Deterministic API test suggestions generated from detected anomaly patterns.
        </p>
      </div>

      <form
        onSubmit={handleFilterSubmit}
        className="p-4 rounded-xl bg-slate-900 border border-slate-800 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
      >
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
        >
          <option value="">All Statuses</option>
          <option value="suggested">suggested</option>
          <option value="accepted">accepted</option>
          <option value="dismissed">dismissed</option>
        </select>
        <select
          value={priority}
          onChange={(e) => setPriority(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
        >
          <option value="">All Priorities</option>
          <option value="high">high</option>
          <option value="medium">medium</option>
          <option value="low">low</option>
        </select>
        <select
          value={testType}
          onChange={(e) => setTestType(e.target.value)}
          className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
        >
          <option value="">All Types</option>
          <option value="load">load</option>
          <option value="negative">negative</option>
          <option value="boundary">boundary</option>
          <option value="security">security</option>
          <option value="smoke">smoke</option>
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

      {loading ? (
        <div className="p-8 rounded-xl bg-slate-900 border border-slate-800 text-center text-sm text-slate-400">
          Loading test cases...
        </div>
      ) : items.length === 0 ? (
        <div className="p-8 rounded-xl bg-slate-900 border border-slate-800 text-center text-sm text-slate-500">
          No generated test cases found matching the current filters.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((tc) => (
            <div
              key={tc.id}
              className="p-5 rounded-xl bg-slate-900 border border-slate-800 space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-100">{tc.title}</h2>
                  {tc.description && (
                    <p className="text-xs text-slate-400 mt-1">{tc.description}</p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 text-xs font-medium">
                    {tc.test_type}
                  </span>
                  <PriorityBadge priority={tc.priority} />
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5">
                  <div className="text-slate-400 font-medium">Suggested Request</div>
                  <div className="flex items-center gap-2">
                    <MethodBadge method={String(tc.suggested_request.method ?? "GET")} />
                    <span className="font-mono text-slate-200">
                      {String(tc.suggested_request.endpoint ?? "/")}
                    </span>
                  </div>
                  <div className="text-slate-400">
                    Expected status:{" "}
                    <span className="font-mono text-slate-200">
                      {String(tc.suggested_request.expected_status ?? "2xx")}
                    </span>
                  </div>
                  {tc.suggested_request.body !== undefined && tc.suggested_request.body !== null && (
                    <pre className="mt-1 p-2 rounded bg-slate-900 text-slate-300 overflow-x-auto">
                      {typeof tc.suggested_request.body === "string"
                        ? tc.suggested_request.body
                        : JSON.stringify(tc.suggested_request.body, null, 2)}
                    </pre>
                  )}
                </div>

                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5">
                  <div className="text-slate-400 font-medium">Assertions</div>
                  {Array.isArray(tc.suggested_request.assertions) &&
                  tc.suggested_request.assertions.length > 0 ? (
                    <ul className="list-disc list-inside space-y-1 font-mono text-emerald-300">
                      {tc.suggested_request.assertions.map((a, idx) => (
                        <li key={idx}>{a}</li>
                      ))}
                    </ul>
                  ) : (
                    <div className="text-slate-500">No explicit assertions listed.</div>
                  )}
                </div>
              </div>
            </div>
          ))}

          <div className="px-4 py-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <span>
              Page {page} of {totalPages} ({total.toLocaleString()} test cases)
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
      )}
    </div>
  );
}
