"use client";

import { AlertCircle, Info } from "lucide-react";

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    SUBMITTED: "bg-amber-50 text-amber-900 border-amber-300",
    IN_REVIEW: "bg-blue-50 text-blue-900 border-blue-300",
    ASSIGNED: "bg-sky-50 text-sky-900 border-sky-300",
    IN_PROGRESS: "bg-slate-100 text-slate-900 border-slate-400",
    RESOLVED: "bg-emerald-50 text-emerald-900 border-emerald-300",
    CLOSED: "bg-slate-100 text-slate-700 border-slate-300",
    REOPENED: "bg-red-50 text-red-900 border-red-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold ${
        styles[status] || "bg-slate-100 text-slate-800 border-slate-300"
      }`}
    >
      {status}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  const styles: Record<string, string> = {
    CRITICAL: "bg-red-50 text-red-900 border-red-300",
    HIGH: "bg-orange-50 text-orange-900 border-orange-300",
    MEDIUM: "bg-amber-50 text-amber-900 border-amber-300",
    LOW: "bg-emerald-50 text-emerald-900 border-emerald-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold ${
        styles[priority] || "bg-slate-100 text-slate-800 border-slate-300"
      }`}
    >
      {priority}
    </span>
  );
}

export function SlaRiskBadge({ risk }: { risk: string }) {
  const styles: Record<string, string> = {
    BREACHED: "bg-red-50 text-red-900 border-red-300",
    AT_RISK: "bg-orange-50 text-orange-900 border-orange-300",
    LOW: "bg-emerald-50 text-emerald-900 border-emerald-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold ${
        styles[risk] || "bg-slate-100 text-slate-800 border-slate-300"
      }`}
    >
      {risk}
    </span>
  );
}

export function PageLoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading content">
      <div className="h-8 w-56 rounded bg-secondary" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-24 rounded-lg border border-border bg-card" />
        ))}
      </div>
      <div className="space-y-3">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="h-16 rounded-lg border border-border bg-card" />
        ))}
      </div>
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900"
    >
      <div className="flex items-center gap-2.5">
        <AlertCircle className="h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-900 hover:bg-red-100"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function StubNotice({
  title = "Notice",
  message,
}: {
  title?: string;
  message: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
      <div>
        <p className="font-semibold">{title}</p>
        <p className="mt-0.5 text-amber-900">{message}</p>
      </div>
    </div>
  );
}

export function AiSuggestionBanner({ text }: { text: string }) {
  return (
    <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
      <div className="flex items-center gap-2 font-semibold text-blue-900">
        <Info className="h-4 w-4 text-blue-700" aria-hidden="true" />
        <span>Automated Suggestion (Advisory Only)</span>
      </div>
      <p className="mt-1.5 whitespace-pre-line text-blue-900">{text}</p>
      <p className="mt-2 text-xs text-blue-800">
        Generated for review only. Official routing and SLA rules come from the Category Master, and human officers make final decisions.
      </p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="card p-8 text-center">
      <h2 className="text-base font-semibold text-foreground">{title}</h2>
      {description && (
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
