import { Card } from "@/components/ui/card";

interface KpiCardProps {
  title: string;
  value: string | number | null | undefined;
  subtitle?: string;
  formula?: string;
}

export function KpiCard({ title, value, subtitle, formula }: KpiCardProps) {
  const display = value === null || value === undefined ? "N/A" : value;
  return (
    <Card className="space-y-1.5" title={formula}>
      <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
        {title}
      </p>
      <p className="text-2xl font-bold text-brand-navy dark:text-white">{display}</p>
      {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
    </Card>
  );
}
