import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";

export function SuppliersPage() {
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "supply_chain_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [region, setRegion] = useState("North America");
  const [leadTime, setLeadTime] = useState("7");
  const [err, setErr] = useState<string | null>(null);

  const suppliersQuery = useQuery({
    queryKey: ["suppliers", page, search],
    queryFn: () =>
      operationsService.listSuppliers({ page, page_size: 20, search: search || undefined }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createSupplier({
        supplier_code: code,
        name,
        region,
        expected_lead_time_days: Number(leadTime),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setCode("");
      setName("");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
    onError: (e) => setErr(extractApiError(e, "Failed to create supplier.")),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Suppliers</h1>
          <p className="text-sm text-slate-500">
            Vendor directory, expected lead times, and reliability scorecards.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" onClick={() => setShowCreate((p) => !p)}>
            <Plus className="h-4 w-4" /> Add Supplier
          </Button>
        )}
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      {showCreate && (
        <Card className="grid gap-3 sm:grid-cols-5">
          <div className="space-y-1">
            <Label>Code</Label>
            <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="SUP-01" />
          </div>
          <div className="space-y-1 sm:col-span-2">
            <Label>Supplier Name</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Region</Label>
            <Input value={region} onChange={(e) => setRegion(e.target.value)} />
          </div>
          <div className="flex items-end gap-2">
            <div className="w-20 space-y-1">
              <Label>Lead (d)</Label>
              <Input type="number" value={leadTime} onChange={(e) => setLeadTime(e.target.value)} />
            </div>
            <Button
              variant="primary"
              disabled={!code || !name || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Save
            </Button>
          </div>
        </Card>
      )}

      <Card className="space-y-4">
        <div className="max-w-sm">
          <Input
            placeholder="Search suppliers..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">Code</th>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Region</th>
                <th className="py-2 pr-4">Lead Time</th>
                <th className="py-2 pr-4">Reliability</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {suppliersQuery.data?.items.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-4 font-mono text-xs">{s.supplier_code}</td>
                  <td className="py-2.5 pr-4 font-medium">
                    <Link to={`/app/suppliers/${s.id}`} className="text-brand-teal hover:underline">
                      {s.name}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-4">{s.region}</td>
                  <td className="py-2.5 pr-4">{s.expected_lead_time_days} days</td>
                  <td className="py-2.5 pr-4">
                    {s.latest_reliability_score !== null
                      ? `${s.latest_reliability_score}/100`
                      : "Insufficient data"}
                  </td>
                  <td className="py-2.5">
                    <StatusBadge status={s.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {suppliersQuery.data && (
          <PaginationBar
            page={suppliersQuery.data.page}
            totalPages={suppliersQuery.data.total_pages}
            total={suppliersQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
