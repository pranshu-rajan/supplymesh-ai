import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Card } from "@/components/ui/card";
import { operationsService } from "@/services/operationsService";

export function SupplierDetailPage() {
  const { id } = useParams<{ id: string }>();

  const supplierQuery = useQuery({
    queryKey: ["supplier", id],
    queryFn: () => operationsService.getSupplier(id!),
    enabled: Boolean(id),
  });

  const riskQuery = useQuery({
    queryKey: ["supplier-risk", id],
    queryFn: () => operationsService.getSupplierRiskScore(id!),
    enabled: Boolean(id),
  });

  const sup = supplierQuery.data;
  const risk = riskQuery.data;

  if (supplierQuery.isLoading) return <p className="text-sm text-slate-500">Loading supplier...</p>;
  if (!sup) return <p className="text-sm text-red-600">Supplier not found.</p>;

  return (
    <div className="space-y-6">
      <div>
        <Link to="/app/suppliers" className="text-xs font-medium text-brand-teal hover:underline">
          ← Back to Suppliers
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">{sup.name}</h1>
        <p className="text-xs text-slate-500">
          {sup.supplier_code} • {sup.region} • Expected Lead Time: {sup.expected_lead_time_days}{" "}
          days
        </p>
      </div>

      {risk && (
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">Weighted Reliability Scorecard</h2>
            <StatusBadge status={risk.risk_tier} />
          </div>
          <p className="text-2xl font-bold">
            {risk.reliability_score !== null
              ? `${risk.reliability_score} / 100`
              : "Insufficient Data"}
          </p>
          <p className="text-xs text-slate-500">{risk.confidence_note}</p>

          {risk.breakdown && (
            <div className="grid gap-3 pt-2 sm:grid-cols-5">
              {Object.entries(risk.breakdown).map(([k, v]) => (
                <div
                  key={k}
                  className="rounded-md border border-slate-200 p-2.5 text-xs dark:border-slate-800"
                >
                  <p className="capitalize text-slate-500">{k.replace(/_/g, " ")}</p>
                  <p className="mt-1 text-base font-semibold">{v}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
