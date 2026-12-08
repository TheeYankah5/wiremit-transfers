import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import type { Status } from "@/lib/api";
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

export function StatusBadge({ status }: { status: Status }) {
  return <span className={cn("badge", BADGES[status])}>{status}</span>;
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

export function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[14px] font-medium text-primary">{label}</span>
      {children}
      {error && <span role="alert" className="mt-1.5 block text-[13px] text-red-600 dark:text-red-400">{error}</span>}
    </label>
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
