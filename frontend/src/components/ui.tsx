import type { ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import type { IncidentSeverity, IncidentStatus } from "@/lib/types";

const severityStyles: Record<IncidentSeverity, string> = {
  critical: "border-rose-400/25 bg-rose-400/10 text-rose-300",
  high: "border-orange-400/25 bg-orange-400/10 text-orange-300",
  medium: "border-amber-300/25 bg-amber-300/10 text-amber-200",
  low: "border-sky-300/25 bg-sky-300/10 text-sky-200",
};

const statusStyles: Record<IncidentStatus, string> = {
  open: "border-rose-400/25 bg-rose-400/10 text-rose-300",
  acknowledged: "border-amber-300/25 bg-amber-300/10 text-amber-200",
  in_progress: "border-sky-300/25 bg-sky-300/10 text-sky-200",
  resolved: "border-emerald-300/25 bg-emerald-300/10 text-emerald-200",
  closed: "border-slate-400/25 bg-slate-400/10 text-slate-300",
};

function titleCase(value: string): string {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function SeverityBadge({ severity }: { severity: string }) {
  const normalized = severity.toLowerCase();
  const style =
    severityStyles[normalized as IncidentSeverity] ??
    "border-slate-400/25 bg-slate-400/10 text-slate-300";

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide ${style}`}
    >
      {titleCase(severity)}
    </span>
  );
}

export function StatusBadge({ status }: { status: IncidentStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-1 text-[11px] font-semibold ${statusStyles[status]}`}
    >
      {titleCase(status)}
    </span>
  );
}

export function Panel({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-2xl border border-[#202c40] bg-[#101827] ${className}`}
    >
      {children}
    </section>
  );
}

export function SectionHeading({
  title,
  detail,
  action,
}: {
  title: string;
  detail?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-4 flex items-center justify-between gap-3">
      <div>
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
        {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
      </div>
      {action}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-rose-400/20 bg-rose-400/[0.06] p-5"
    >
      <div className="flex items-start gap-3">
        <AlertCircle aria-hidden="true" className="mt-0.5 shrink-0 text-rose-300" size={18} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-rose-200">Unable to load data</p>
          <p className="mt-1 break-words text-xs leading-5 text-rose-200/70">{message}</p>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-rose-300/20 px-3 py-2 text-xs font-medium text-rose-100 transition hover:bg-rose-300/10"
        >
          <RefreshCw size={13} />
          Retry
        </button>
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  detail,
}: {
  title: string;
  detail: string;
}) {
  return (
    <div className="flex min-h-36 flex-col items-center justify-center px-5 py-8 text-center">
      <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-full border border-[#2b3850] bg-[#151f30] text-slate-500">
        <span className="h-1.5 w-1.5 rounded-full bg-slate-500" />
      </div>
      <p className="text-sm font-medium text-slate-300">{title}</p>
      <p className="mt-1 max-w-sm text-xs leading-5 text-slate-500">{detail}</p>
    </div>
  );
}

export function LoadingState({ label = "Loading data" }: { label?: string }) {
  return (
    <div
      role="status"
      aria-label={label}
      className="space-y-5"
    >
      <span className="sr-only">{label}</span>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <div
            key={index}
            className="h-28 animate-pulse rounded-2xl border border-[#202c40] bg-[#101827]"
          />
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        {Array.from({ length: 2 }, (_, index) => (
          <div
            key={index}
            className="h-72 animate-pulse rounded-2xl border border-[#202c40] bg-[#101827]"
          />
        ))}
      </div>
    </div>
  );
}
