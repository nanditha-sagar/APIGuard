import { useEffect, useState, type FormEvent } from "react";
import {
  Check,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  RotateCw,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { api } from "../services/api";
import type { ApiKeyOut } from "../types/api";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export function ApiKeysPage() {
  const [keys, setKeys] = useState<ApiKeyOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [revealedKey, setRevealedKey] = useState<{ name: string; value: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [busyKeyId, setBusyKeyId] = useState<number | null>(null);

  const [snippetTab, setSnippetTab] = useState<"python" | "javascript">("python");

  const loadKeys = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getApiKeys();
      setKeys(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load API keys.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadKeys();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (creating || newName.trim().length < 2) return;
    setCreating(true);
    setError(null);
    try {
      const res = await api.createApiKey(newName.trim());
      setRevealedKey({ name: res.key.name, value: res.plaintext_key });
      setCopied(false);
      setNewName("");
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create API key.");
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (key: ApiKeyOut) => {
    setBusyKeyId(key.id);
    setError(null);
    try {
      await api.revokeApiKey(key.id);
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke API key.");
    } finally {
      setBusyKeyId(null);
    }
  };

  const handleRotate = async (key: ApiKeyOut) => {
    setBusyKeyId(key.id);
    setError(null);
    try {
      const res = await api.rotateApiKey(key.id);
      setRevealedKey({ name: res.key.name, value: res.plaintext_key });
      setCopied(false);
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rotate API key.");
    } finally {
      setBusyKeyId(null);
    }
  };

  const handleCopy = async (value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore clipboard failures in restricted contexts
    }
  };

  const pythonSnippet = `import requests

resp = requests.post(
    "${BASE_URL}/api/v1/ingest/logs",
    headers={
        "Content-Type": "application/json",
        "X-API-Key": "${revealedKey?.value ?? "YOUR_APIGUARD_API_KEY"}",
    },
    json={
        "method": "POST",
        "endpoint": "/api/v1/orders",
        "status_code": 200,
        "latency_ms": 142.5,
        "payload_size_bytes": 512,
        "request_timestamp": "2025-01-15T14:22:00Z",
    },
    timeout=10,
)
resp.raise_for_status()
print(resp.json())`;

  const jsSnippet = `const response = await fetch("${BASE_URL}/api/v1/ingest/logs", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-API-Key": "${revealedKey?.value ?? "YOUR_APIGUARD_API_KEY"}",
  },
  body: JSON.stringify({
    method: "POST",
    endpoint: "/api/v1/orders",
    status_code: 200,
    latency_ms: 142.5,
    payload_size_bytes: 512,
    request_timestamp: new Date().toISOString(),
  }),
});

if (!response.ok) {
  throw new Error(\`Ingest failed: \${response.status}\`);
}
const result = await response.json();
console.log(result);`;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">API Keys</h1>
          <p className="text-sm text-slate-400">
            Generate and manage scoped <span className="font-mono text-slate-300">X-API-Key</span>{" "}
            credentials for external log ingestion into your workspace.
          </p>
        </div>
        <button
          type="button"
          onClick={loadKeys}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-200 border border-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Create Key Form */}
      <form
        onSubmit={handleCreate}
        className="p-4 rounded-xl bg-slate-900 border border-slate-800 flex flex-col sm:flex-row gap-3"
      >
        <input
          type="text"
          required
          minLength={2}
          maxLength={100}
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="Key name (e.g. Production Gateway)"
          className="flex-1 px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
        />
        <button
          type="submit"
          disabled={creating || newName.trim().length < 2}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white disabled:opacity-50"
        >
          <Plus className="h-4 w-4" />
          {creating ? "Generating..." : "Generate API Key"}
        </button>
      </form>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* One-time Plaintext Key Reveal */}
      {revealedKey && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-emerald-300 text-sm font-semibold">
              <ShieldAlert className="h-4 w-4" />
              New API Key Created: {revealedKey.name}
            </div>
            <button
              type="button"
              onClick={() => setRevealedKey(null)}
              className="text-xs text-slate-400 hover:text-slate-200"
            >
              Dismiss
            </button>
          </div>
          <p className="text-xs text-emerald-200/80">
            Copy this key now. For your security, it will never be shown again.
          </p>
          <div className="flex items-center gap-2">
            <code className="flex-1 px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 font-mono text-xs text-emerald-300 overflow-x-auto">
              {revealedKey.value}
            </code>
            <button
              type="button"
              onClick={() => handleCopy(revealedKey.value)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-100 border border-slate-700"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      )}

      {/* Keys Table */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-400">Loading API keys...</div>
        ) : keys.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No API keys yet. Generate one above to start sending logs from external services.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase">
                <tr>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Prefix</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3">Last Used</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {keys.map((k) => (
                  <tr key={k.id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-medium text-slate-200 flex items-center gap-2">
                      <KeyRound className="h-3.5 w-3.5 text-indigo-400" />
                      {k.name}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">{k.key_prefix}...</td>
                    <td className="px-4 py-3">
                      {k.is_active ? (
                        <span className="inline-flex items-center rounded px-2 py-0.5 text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center rounded px-2 py-0.5 text-xs font-medium bg-rose-500/15 text-rose-300 border border-rose-500/30">
                          Revoked
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {new Date(k.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={!k.is_active || busyKeyId === k.id}
                          onClick={() => handleRotate(k)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700 disabled:opacity-40"
                          title="Revoke and generate replacement key"
                        >
                          <RotateCw className="h-3 w-3" />
                          Rotate
                        </button>
                        <button
                          type="button"
                          disabled={!k.is_active || busyKeyId === k.id}
                          onClick={() => handleRevoke(k)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-rose-500/15 hover:bg-rose-500/25 text-xs text-rose-300 border border-rose-500/30 disabled:opacity-40"
                          title="Revoke key"
                        >
                          <Trash2 className="h-3 w-3" />
                          Revoke
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Integration Examples */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-100">External Ingestion Examples</h2>
            <p className="text-xs text-slate-400">
              Send logs from your services to <span className="font-mono text-slate-300">POST /api/v1/ingest/logs</span>{" "}
              (or <span className="font-mono text-slate-300">/ingest/logs/batch</span>).
            </p>
          </div>
          <div className="inline-flex rounded-lg bg-slate-950 border border-slate-800 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setSnippetTab("python")}
              className={`px-3 py-1.5 rounded-md font-medium ${
                snippetTab === "python" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Python (requests)
            </button>
            <button
              type="button"
              onClick={() => setSnippetTab("javascript")}
              className={`px-3 py-1.5 rounded-md font-medium ${
                snippetTab === "javascript" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              JavaScript (fetch)
            </button>
          </div>
        </div>

        <pre className="p-4 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto">
          {snippetTab === "python" ? pythonSnippet : jsSnippet}
        </pre>
      </div>
    </div>
  );
}
