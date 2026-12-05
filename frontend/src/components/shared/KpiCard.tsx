import { HelpCircle } from "lucide-react";
import { Card } from "@/components/ui/card";

interface KpiCardProps {
  title: string;
  value: string | number | null | undefined;
  subtitle?: string;
  formula?: string;
  accent?: "default" | "teal" | "warning" | "danger";
}

const ACCENT_BORDER: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "",
  teal: "border-l-2 border-l-brand-teal",
  warning: "border-l-2 border-l-brand-warning",
  danger: "border-l-2 border-l-brand-danger",
};

export function KpiCard({ title, value, subtitle, formula, accent = "default" }: KpiCardProps) {
  const display = value === null || value === undefined ? "N/A" : value;
  return (
    <Card
      className={`space-y-1.5 transition-colors hover:border-slate-300 dark:hover:border-slate-700 ${ACCENT_BORDER[accent]}`}
      title={formula}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {title}
        </p>
        {formula && (
          <span
            title={formula}
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
          >
            <HelpCircle className="h-3.5 w-3.5" />
          </span>
        )}
      </div>
      <p className="font-mono text-2xl font-bold tracking-tight tabular-nums text-brand-navy dark:text-white">
        {display}
      </p>
      {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
    </Card>
  );
}
