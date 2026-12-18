export function MethodBadge({ method }: { method: string }) {
  const m = method.toUpperCase();
  const colors: Record<string, string> = {
    GET: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    POST: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    PUT: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    PATCH: "bg-purple-500/15 text-purple-300 border-purple-500/30",
    DELETE: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  };
  const cls = colors[m] ?? "bg-slate-700/50 text-slate-300 border-slate-600";
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 text-xs font-semibold border ${cls}`}>
      {m}
    </span>
  );
}

export function HttpStatusBadge({ code }: { code: number }) {
  let cls = "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  if (code >= 500) {
    cls = "bg-rose-500/15 text-rose-300 border-rose-500/30";
  } else if (code >= 400) {
    cls = "bg-amber-500/15 text-amber-300 border-amber-500/30";
  } else if (code >= 300) {
    cls = "bg-sky-500/15 text-sky-300 border-sky-500/30";
  }
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 text-xs font-mono font-semibold border ${cls}`}>
      {code}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  const p = priority.toLowerCase();
  const cls =
    p === "high"
      ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
      : p === "medium"
        ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
        : "bg-slate-700/60 text-slate-300 border-slate-600";
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 text-xs font-medium capitalize border ${cls}`}>
      {p}
    </span>
  );
}

export function FlagChip({ flag }: { flag: string }) {
  return (
    <span className="inline-flex items-center rounded-md bg-indigo-500/15 px-2 py-0.5 text-xs font-medium text-indigo-300 border border-indigo-500/30">
      {flag}
    </span>
  );
}
