import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Globe, RefreshCw } from "lucide-react";
import { DetailDrawer } from "@/components/shared/DetailDrawer";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { intelService } from "@/services/intelService";
import { intelligenceService, type RiskAlertItem } from "@/services/intelligenceService";

export function RiskCenterPage() {
  const { activeRole } = useAuth();
  const canMutate =
    activeRole === "administrator" ||
    activeRole === "supply_chain_manager" ||
    activeRole === "warehouse_manager" ||
    activeRole === "logistics_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [severity, setSeverity] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [newsQuery, setNewsQuery] = useState("port congestion freight shipping strike");
  const [useTavily, setUseTavily] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState<RiskAlertItem | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const summaryQuery = useQuery({
    queryKey: ["risks-summary"],
    queryFn: intelligenceService.getRiskSummary,
  });

  const disruptionsQuery = useQuery({
    queryKey: ["global-disruptions", newsQuery, useTavily],
    queryFn: () => intelService.getDisruptions(newsQuery, useTavily),
  });

  const risksQuery = useQuery({
    queryKey: ["risks", page, severity, statusFilter],
    queryFn: () =>
      intelligenceService.listRisks({
        page,
        page_size: 15,
        severity: severity || undefined,
        status: statusFilter || undefined,
      }),
  });

  const scanMutation = useMutation({
    mutationFn: intelligenceService.scanRisks,
    onSuccess: (res) => {
      setMsg(`Risk scan completed (${res.new_alerts_created} new alerts detected).`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["risks"] });
      void queryClient.invalidateQueries({ queryKey: ["risks-summary"] });
    },
    onError: (e) => setErr(extractApiError(e, "Risk scan failed.")),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, next }: { id: string; next: string }) =>
      intelligenceService.updateRiskStatus(id, next),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["risks"] });
      void queryClient.invalidateQueries({ queryKey: ["risks-summary"] });
    },
    onError: (e) => setErr(extractApiError(e, "Status update failed.")),
  });

  const openSev = summaryQuery.data?.open_by_severity ?? {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Supply Chain Risk Center</h1>
          <p className="text-sm text-slate-500">
            Idempotent risk detection across inventory shortages, delays, suppliers, and capacity.
          </p>
        </div>
        {canMutate && (
          <Button
            variant="primary"
            size="sm"
            disabled={scanMutation.isPending}
            onClick={() => scanMutation.mutate()}
          >
            <RefreshCw className="h-4 w-4" />{" "}
            {scanMutation.isPending ? "Scanning..." : "Run Risk Scan"}
          </Button>
        )}
      </div>

      {msg && <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{msg}</div>}
      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <div className="grid gap-4 sm:grid-cols-4">
        {["critical", "high", "medium", "low"].map((sev) => (
          <Card key={sev}>
            <p className="text-xs uppercase text-slate-500">{sev} Open Alerts</p>
            <p className="mt-1 text-2xl font-bold">{openSev[sev] ?? 0}</p>
          </Card>
        ))}
      </div>

      <Card className="space-y-4">
        <div className="flex flex-wrap gap-3">
          <select
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Severities</option>
            {["critical", "high", "medium", "low", "info"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Statuses</option>
            {["open", "acknowledged", "in_progress", "resolved"].map((s) => (
              <option key={s} value={s}>
                {s.replace("_", " ")}
              </option>
            ))}
          </select>
        </div>

        <div className="divide-y divide-slate-200 dark:divide-slate-800">
          {risksQuery.data?.items.map((alert) => (
            <div key={alert.id} className="space-y-2 py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedAlert(alert)}
                  className="flex items-center gap-2 text-left hover:underline"
                >
                  <StatusBadge status={alert.severity} />
                  <span className="font-semibold">{alert.title}</span>
                </button>
                <div className="flex items-center gap-2">
                  <StatusBadge status={alert.status} />
                  {canMutate && alert.status !== "resolved" && (
                    <select
                      aria-label={`Update status for ${alert.title}`}
                      value={alert.status}
                      onChange={(e) =>
                        statusMutation.mutate({ id: alert.id, next: e.target.value })
                      }
                      className="h-7 rounded border border-slate-300 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                    >
                      <option value="open">Open</option>
                      <option value="acknowledged">Acknowledged</option>
                      <option value="in_progress">In Progress</option>
                      <option value="resolved">Resolved</option>
                    </select>
                  )}
                </div>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{alert.description}</p>
              <p className="text-xs font-medium text-brand-teal">
                Recommended: {alert.recommendation}
              </p>
            </div>
          ))}
          {risksQuery.data?.items.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400">
              No operational alerts match the selected filters.
            </p>
          )}
        </div>

        {risksQuery.data && (
          <PaginationBar
            page={risksQuery.data.page}
            totalPages={risksQuery.data.total_pages}
            total={risksQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>

      {/* External Live Supply Chain Disruption Feed (GDELT / Tavily) */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-brand-teal" />
            <div>
              <h2 className="text-base font-semibold">Live Global Disruption Feed</h2>
              <p className="text-xs text-slate-500">
                Real-time logistics, port, and freight news via{" "}
                <span className="font-mono">
                  {disruptionsQuery.data?.provider ?? "gdelt_doc_2.0"}
                </span>{" "}
                (cached 6h).
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              aria-label="Global disruption topic"
              value={newsQuery}
              onChange={(e) => setNewsQuery(e.target.value)}
              className="w-56 text-xs"
            />
            <label className="flex items-center gap-1.5 text-xs">
              <input
                type="checkbox"
                checked={useTavily}
                onChange={(e) => setUseTavily(e.target.checked)}
              />
              <span>Prefer Tavily</span>
            </label>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          {disruptionsQuery.data?.articles.slice(0, 6).map((art, idx) => (
            <a
              key={idx}
              href={art.url}
              target="_blank"
              rel="noreferrer"
              className="flex flex-col justify-between rounded-md border border-slate-200 p-3 text-xs transition-colors hover:border-brand-teal dark:border-slate-800"
            >
              <div className="space-y-1">
                <div className="flex items-start justify-between gap-2 font-medium text-brand-navy dark:text-slate-100">
                  <span>{art.title}</span>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                </div>
                {art.snippet && <p className="line-clamp-2 text-slate-500">{art.snippet}</p>}
              </div>
              <p className="mt-2 font-mono text-[10px] text-slate-400">
                {art.source}
                {art.country ? ` • ${art.country}` : ""}
              </p>
            </a>
          ))}
          {disruptionsQuery.data?.articles.length === 0 && (
            <p className="text-xs text-slate-400">
              No matching external disruption articles retrieved right now.
            </p>
          )}
        </div>
      </Card>

      <DetailDrawer
        open={Boolean(selectedAlert)}
        onClose={() => setSelectedAlert(null)}
        title={selectedAlert?.title ?? "Alert Details"}
        subtitle={
          selectedAlert
            ? `${selectedAlert.alert_type.replace(/_/g, " ")} • ${selectedAlert.entity_type}`
            : undefined
        }
      >
        {selectedAlert && (
          <div className="space-y-4 text-xs">
            <div className="flex items-center gap-2">
              <StatusBadge status={selectedAlert.severity} />
              <StatusBadge status={selectedAlert.status} />
            </div>
            <p className="text-sm text-slate-700 dark:text-slate-300">
              {selectedAlert.description}
            </p>
            <div className="rounded-md border border-teal-200 bg-teal-50 p-3 text-teal-900 dark:border-teal-900/40 dark:bg-teal-950/30 dark:text-teal-200">
              <strong>Recommended Action:</strong> {selectedAlert.recommendation}
            </div>
            <div>
              <p className="mb-1.5 font-semibold uppercase tracking-wider text-slate-500">
                Verified Database Evidence
              </p>
              <pre className="overflow-x-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] dark:border-slate-800 dark:bg-slate-950">
                {JSON.stringify(selectedAlert.evidence, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
}
