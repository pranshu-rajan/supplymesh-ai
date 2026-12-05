import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus, Upload } from "lucide-react";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";
import { downloadCsvFile } from "@/utils/download";

export function ProductsPage() {
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "supply_chain_manager";
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);
  const [sku, setSku] = useState("");
  const [name, setName] = useState("");
  const [unitPrice, setUnitPrice] = useState("25.00");
  const [unitCost, setUnitCost] = useState("15.00");
  const [reorderLevel, setReorderLevel] = useState("10");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["products", search, page],
    queryFn: () =>
      operationsService.listProducts({ search: search || undefined, page, page_size: 15 }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createProduct({
        sku,
        name,
        unit_price: Number(unitPrice),
        unit_cost: Number(unitCost),
        reorder_level: Number(reorderLevel),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setSku("");
      setName("");
      setFeedback("Product created.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Failed to create product.")),
  });

  const archiveMutation = useMutation({
    mutationFn: (id: string) => operationsService.archiveProduct(id),
    onSuccess: () => {
      setFeedback("Product archived.");
      void queryClient.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Failed to archive product.")),
  });

  const handleExport = async () => {
    const csv = await operationsService.exportProductsCsv();
    downloadCsvFile("supplymesh-products.csv", csv);
  };

  const handleImport = async (file: File | undefined) => {
    if (!file) return;
    try {
      const res = await operationsService.importProductsCsv(file);
      setFeedback(`Imported ${res.processed_rows}/${res.total_rows} products.`);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["products"] });
    } catch (err) {
      setErrorMsg(extractApiError(err, "CSV import failed."));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Products Catalog</h1>
          <p className="text-sm text-slate-500">
            Manage SKUs, pricing, procurement costs, and reorder thresholds.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={handleExport}>
            <Download className="h-4 w-4" /> Export CSV
          </Button>
          {canEdit && (
            <>
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900">
                <Upload className="h-4 w-4" /> Import CSV
                <input
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={(e) => void handleImport(e.target.files?.[0])}
                />
              </label>
              <Button size="sm" variant="primary" onClick={() => setShowCreate((p) => !p)}>
                <Plus className="h-4 w-4" /> Add Product
              </Button>
            </>
          )}
        </div>
      </div>

      {feedback && (
        <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{feedback}</div>
      )}
      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      {showCreate && (
        <Card className="space-y-4">
          <h2 className="text-base font-semibold">New Product</h2>
          <div className="grid gap-3 sm:grid-cols-5">
            <div className="space-y-1">
              <Label htmlFor="prod-sku">SKU</Label>
              <Input id="prod-sku" value={sku} onChange={(e) => setSku(e.target.value)} />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="prod-name">Name</Label>
              <Input id="prod-name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="prod-price">Unit Price</Label>
              <Input
                id="prod-price"
                type="number"
                step="0.01"
                value={unitPrice}
                onChange={(e) => setUnitPrice(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="prod-cost">Unit Cost</Label>
              <Input
                id="prod-cost"
                type="number"
                step="0.01"
                value={unitCost}
                onChange={(e) => setUnitCost(e.target.value)}
              />
            </div>
          </div>
          <div className="flex items-end justify-between gap-3">
            <div className="w-40 space-y-1">
              <Label htmlFor="prod-rop">Reorder Level</Label>
              <Input
                id="prod-rop"
                type="number"
                value={reorderLevel}
                onChange={(e) => setReorderLevel(e.target.value)}
              />
            </div>
            <Button
              variant="primary"
              disabled={!sku || !name || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Save Product
            </Button>
          </div>
        </Card>
      )}

      <Card className="space-y-4">
        <div className="max-w-sm">
          <Input
            placeholder="Search by SKU or product name..."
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
                <th className="py-2 pr-4">SKU</th>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Price</th>
                <th className="py-2 pr-4">Cost</th>
                <th className="py-2 pr-4">Reorder</th>
                <th className="py-2 pr-4">Status</th>
                {canEdit && <th className="py-2 text-right">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {productsQuery.data?.items.map((p) => (
                <tr key={p.id}>
                  <td className="py-2.5 pr-4 font-mono text-xs">{p.sku}</td>
                  <td className="py-2.5 pr-4 font-medium">{p.name}</td>
                  <td className="py-2.5 pr-4">${p.unit_price}</td>
                  <td className="py-2.5 pr-4">${p.unit_cost}</td>
                  <td className="py-2.5 pr-4">{p.reorder_level}</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge status={p.is_active ? "active" : "inactive"} />
                  </td>
                  {canEdit && (
                    <td className="py-2.5 text-right">
                      {p.is_active && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => archiveMutation.mutate(p.id)}
                        >
                          Archive
                        </Button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
              {productsQuery.data?.items.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-400">
                    No products found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {productsQuery.data && (
          <PaginationBar
            page={productsQuery.data.page}
            totalPages={productsQuery.data.total_pages}
            total={productsQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
