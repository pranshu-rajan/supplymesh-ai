import { Card } from "@/components/ui/card";

export function KpiSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <Card key={i} className="space-y-3">
          <div className="h-3 w-24 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-7 w-28 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-2.5 w-36 animate-pulse rounded bg-slate-100 dark:bg-slate-800/70" />
        </Card>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="space-y-2.5 py-2" aria-busy="true" aria-label="Loading records">
      {Array.from({ length: rows }).map((_, r) => (
        <div
          key={r}
          className="grid gap-3 border-b border-slate-100 py-2.5 dark:border-slate-800/70"
          style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
        >
          {Array.from({ length: cols }).map((__, c) => (
            <div key={c} className="h-3.5 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ChartSkeleton({ heightClass = "h-64" }: { heightClass?: string }) {
  return (
    <div
      className={`${heightClass} w-full animate-pulse rounded-lg border border-slate-200/80 bg-slate-100/70 dark:border-slate-800 dark:bg-slate-900/60`}
    />
  );
}
