"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from "lucide-react";
import type { Stage, Status } from "@/lib/api";
import { cn } from "@/lib/utils";

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("glass-card", className)}>{children}</div>;
}

export function PageHeader({ title, subtitle, action }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

const BADGES: Record<Status, string> = { PENDING: "badge-warning", PAID: "badge-success", FAILED: "badge-error", CANCELLED: "badge-neutral" };
const STAGES: Record<Stage, string> = {
  AWAITING_PAYMENT: "Waiting for payment", IN_REVIEW: "Being checked", WAITING_FOR_ACCOUNT: "Waiting for them",
  WAITING_FOR_ID: "Waiting for their ID", READY_TO_COLLECT: "Ready to collect", SENDING: "On its way",
};

export function StatusBadge({ status, stage }: { status: Status; stage?: Stage | null }) {
  return <span className={cn("badge", BADGES[status])}>{status === "PENDING" && stage ? STAGES[stage] : status}</span>;
}

const TONES = {
  info: { icon: Info, cls: "border-blue-200 bg-blue-50 text-blue-800 dark:border-blue-500/30 dark:bg-blue-500/10 dark:text-blue-200" },
  success: { icon: CheckCircle2, cls: "border-brand-200 bg-brand-25 text-brand-800 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-200" },
  warning: { icon: AlertTriangle, cls: "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200" },
  error: { icon: XCircle, cls: "border-red-200 bg-red-50 text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200" },
};

export function Alert({ tone = "info", children, className }: { tone?: keyof typeof TONES; children: ReactNode; className?: string }) {
  const { icon: Icon, cls } = TONES[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cn("flex gap-3 rounded-xl border px-4 py-3 text-[14px] leading-relaxed", cls, className)}>
      <Icon className="mt-0.5 size-[18px] shrink-0" aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex min-h-[40vh] flex-col items-center justify-center gap-3 text-secondary" role="status">
      <Loader2 className="size-7 animate-spin text-brand-600" aria-hidden />
      <p className="text-[14px]">{label}</p>
    </div>
  );
}

/** Shows what useApi loaded: a spinner, an error, or the content. */
export function Load<T>({ from, children }: { from: { data?: T; error?: Error }; children: (data: T) => ReactNode }) {
  if (from.error) return <Alert tone="error">{from.error.message}</Alert>;
  if (from.data === undefined) return <LoadingBlock />;
  return children(from.data);
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[14px] font-medium text-primary">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-[13px] text-secondary">{hint}</span>}
    </label>
  );
}

export function Submit({ busy, children, className, disabled }: { busy: boolean; children: ReactNode; className?: string; disabled?: boolean }) {
  return (
    <button type="submit" disabled={busy || disabled} className={cn("btn-brand", className)}>
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

/** A row of choices, of which one is on. */
export function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: ReactNode }[]; onChange: (value: T) => void }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)} className={cn("rounded-xl border px-3.5 py-2 text-[13.5px] font-medium transition-colors", value === o.value ? "!border-brand-600 bg-brand-600 text-white" : "bg-surface text-secondary hover:text-primary")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Rows({ rows }: { rows: [label: string, value: ReactNode][] }) {
  return (
    <dl className="divide-y text-[14px]">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4 py-2.5">
          <dt className="text-secondary">{label}</dt>
          <dd className="text-right font-medium tabular-nums text-primary">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function EmptyState({ icon, title, children, action }: { icon: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <span className="grid size-14 place-items-center rounded-2xl bg-brand-25 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">{icon}</span>
      <h2 className="mt-4 text-[17px] font-semibold">{title}</h2>
      {children && <p className="mt-1.5 max-w-sm text-[14px] text-secondary">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

/** A dialog over the page. The browser's own <dialog>: it keeps the keyboard inside and closes on Escape. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-label={title} className="glass-card animate-arrive m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto p-6 backdrop:bg-black/50">
      <div className="mb-4 flex items-start justify-between gap-3">
        <h2 className="text-[18px] font-semibold text-primary">{title}</h2>
        <button type="button" onClick={() => ref.current?.close()} className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700" aria-label="Close"><X className="size-4" /></button>
      </div>
      {children}
    </dialog>
  );
}
