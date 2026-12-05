import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { intelligenceService } from "@/services/intelligenceService";

export function RecommendationsPage() {
  const { activeRole } = useAuth();
  const canApprove = activeRole === "administrator" || activeRole === "supply_chain_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const recsQuery = useQuery({
    queryKey: ["recommendations", page],
    queryFn: () => intelligenceService.listRecommendations({ page, page_size: 20 }),
  });

  const generateMutation = useMutation({
    mutationFn: intelligenceService.generateRecommendations,
    onSuccess: (res) => {
      setMsg(`Generated ${res.created} new recommendation(s).`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["recommendations"] });
    },
    onError: (e) => setErr(extractApiError(e, "Failed to generate recommendations.")),
  });

  const approveMutation = useMutation({
    mutationFn: (id: string) => intelligenceService.approveRecommendation(id),
    onSuccess: (res) => {
      setMsg(
        res.draft_purchase_order
          ? `Approved! Created draft Purchase Order ${res.draft_purchase_order}.`
          : "Recommendation approved."
      );
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["recommendations"] });
    },
    onError: (e) => setErr(extractApiError(e, "Approval failed.")),
  });

  const rejectMutation = useMutation({
    mutationFn: (id: string) => intelligenceService.rejectRecommendation(id),
    onSuccess: () => {
      setMsg("Recommendation rejected.");
      void queryClient.invalidateQueries({ queryKey: ["recommendations"] });
    },
    onError: (e) => setErr(extractApiError(e, "Rejection failed.")),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Intelligent Recommendations</h1>
          <p className="text-sm text-slate-500">
            Manager approval is required before drafting purchase orders or modifying operations.
          </p>
        </div>
        {canApprove && (
          <Button
            variant="primary"
            size="sm"
            disabled={generateMutation.isPending}
            onClick={() => generateMutation.mutate()}
          >
            {generateMutation.isPending ? "Generating..." : "Generate Recommendations"}
          </Button>
        )}
      </div>

      {msg && <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{msg}</div>}
      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <Card className="space-y-4">
        <div className="divide-y divide-slate-200 dark:divide-slate-800">
          {recsQuery.data?.items.map((rec) => (
            <div
              key={rec.id}
              className="flex flex-wrap items-center justify-between gap-4 py-3 text-sm"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <StatusBadge status={rec.priority} />
                  <span className="font-semibold capitalize">
                    {rec.recommendation_type.replace(/_/g, " ")}
                  </span>
                  <StatusBadge status={rec.status} />
                </div>
                <p>{rec.explanation}</p>
                <p className="text-xs text-slate-500">Evidence: {JSON.stringify(rec.evidence)}</p>
              </div>
              {canApprove && rec.status === "pending" && (
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => approveMutation.mutate(rec.id)}
                  >
                    Approve
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => rejectMutation.mutate(rec.id)}>
                    Reject
                  </Button>
                </div>
              )}
            </div>
          ))}
          {recsQuery.data?.items.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400">
              No recommendations generated yet.
            </p>
          )}
        </div>

        {recsQuery.data && (
          <PaginationBar
            page={recsQuery.data.page}
            totalPages={recsQuery.data.total_pages}
            total={recsQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
