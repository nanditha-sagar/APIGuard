import { useEffect, useState, type FormEvent } from "react";
import { BrainCircuit, CheckCircle2, Play, RefreshCw } from "lucide-react";
import { api } from "../services/api";
import type { ModelStatusResponse, TrainResponse } from "../types/api";

export function ModelPage() {
  const [status, setStatus] = useState<ModelStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [windowSize, setWindowSize] = useState("10000");
  const [contamination, setContamination] = useState("0.05");
  const [training, setTraining] = useState(false);
  const [trainResult, setTrainResult] = useState<TrainResponse | null>(null);
  const [trainError, setTrainError] = useState<string | null>(null);

  const loadStatus = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getModelStatus();
      setStatus(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load model status.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStatus();
  }, []);

  useEffect(() => {
    if (status?.training_status !== "training") return;
    const timer = setInterval(loadStatus, 3000);
    return () => clearInterval(timer);
  }, [status?.training_status]);

  const handleTrain = async (e: FormEvent) => {
    e.preventDefault();
    setTraining(true);
    setTrainError(null);
    setTrainResult(null);
    try {
      const res = await api.trainModel({
        window_size: Number(windowSize),
        contamination: Number(contamination),
      });
      setTrainResult(res);
      await loadStatus();
    } catch (err) {
      setTrainError(err instanceof Error ? err.message : "Model training failed.");
    } finally {
      setTraining(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Isolation Forest Model</h1>
          <p className="text-sm text-slate-400">
            Inspect active ML model metadata and trigger retraining on recent ingested logs.
          </p>
        </div>
        <button
          type="button"
          onClick={loadStatus}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-200 border border-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh Status
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Status Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400">Model State</div>
          <div className="mt-1.5 text-lg font-bold">
            {loading ? (
              "—"
            ) : status?.training_status === "training" ? (
              <span className="text-sky-400">Training</span>
            ) : status?.training_status === "failed" ? (
              <span className="text-rose-400">Training Failed</span>
            ) : status?.loaded ? (
              <span className="text-emerald-400">Loaded</span>
            ) : (
              <span className="text-amber-400">Cold Start</span>
            )}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400">Model Version</div>
          <div className="mt-1.5 text-sm font-mono font-semibold text-slate-200 truncate">
            {loading ? "—" : status?.model_version ?? "None"}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400">Trained At</div>
          <div className="mt-1.5 text-xs font-mono text-slate-300">
            {loading
              ? "—"
              : status?.trained_at
                ? new Date(status.trained_at).toLocaleString()
                : "Never"}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400">Estimators</div>
          <div className="mt-1.5 text-lg font-bold text-slate-100">
            {loading ? "—" : status?.n_estimators ?? "—"}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400">Contamination</div>
          <div className="mt-1.5 text-lg font-bold text-slate-100">
            {loading
              ? "—"
              : status?.contamination !== null && status?.contamination !== undefined
                ? `${(status.contamination * 100).toFixed(1)}%`
                : "—"}
          </div>
        </div>
      </div>

      {/* Auto-Training Progress & Error Banner */}
      {status && (
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-300 font-medium">
              {status.loaded ? "Automatic Retraining Progress" : "Automatic Initial Training Progress"}
            </span>
            <span className="font-mono text-slate-400">
              {status.eligible_logs.toLocaleString()} / {status.next_train_at.toLocaleString()} logs ({status.progress_percent}%)
            </span>
          </div>
          <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800">
            <div
              className="h-full bg-indigo-500 transition-all duration-300"
              style={{ width: `${Math.min(100, status.progress_percent)}%` }}
            />
          </div>
          {status.training_status === "failed" && status.last_error && (
            <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">
              Last training error: {status.last_error}
              {status.loaded && " (Previous working model remains active.)"}
            </div>
          )}
        </div>
      )}

      {/* Train Form */}
      <div className="p-6 rounded-xl bg-slate-900 border border-slate-800 max-w-xl space-y-4">
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-5 w-5 text-indigo-400" />
          <h2 className="text-base font-semibold text-slate-100">Train New Model</h2>
        </div>
        <p className="text-xs text-slate-400">
          Requires at least 10 ingested API logs in the database. Artifacts are persisted to{" "}
          <span className="font-mono text-slate-300">app/ml/artifacts/</span>.
        </p>

        <form onSubmit={handleTrain} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Window Size</label>
              <input
                type="number"
                min={1}
                required
                value={windowSize}
                onChange={(e) => setWindowSize(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Contamination (0.01 - 0.5)
              </label>
              <input
                type="number"
                min={0.001}
                max={0.5}
                step="0.01"
                required
                value={contamination}
                onChange={(e) => setContamination(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          {trainError && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">
              {trainError}
            </div>
          )}

          {trainResult && (
            <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs space-y-1">
              <div className="flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="h-4 w-4" />
                Training succeeded
              </div>
              <div>Version: {trainResult.model_version}</div>
              <div>
                Trained on {trainResult.trained_on} logs (anomaly ratio:{" "}
                {(trainResult.anomaly_ratio * 100).toFixed(2)}%)
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={training}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {training ? "Training..." : "Train Model"}
          </button>
        </form>
      </div>
    </div>
  );
}
