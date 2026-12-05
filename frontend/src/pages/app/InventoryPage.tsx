import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";

export function InventoryPage() {
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "warehouse_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [warehouseId, setWarehouseId] = useState("");
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("20");
  const [destWhId, setDestWhId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const inventoryQuery = useQuery({
    queryKey: ["inventory", page, lowStockOnly],
    queryFn: () =>
      operationsService.listInventory({ page, page_size: 20, low_stock_only: lowStockOnly }),
  });

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const productsQuery = useQuery({
    queryKey: ["products-select"],
    queryFn: () => operationsService.listProducts({ page: 1, page_size: 100 }),
  });

  const recsQuery = useQuery({
    queryKey: ["reorder-recs"],
    queryFn: operationsService.getReorderRecommendations,
  });

  const receiveMutation = useMutation({
    mutationFn: () =>
      operationsService.receiveInventory({
        warehouse_id: warehouseId,
        product_id: productId,
        quantity: Number(qty),
      }),
    onSuccess: () => {
      setMsg("Inventory received.");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["reorder-recs"] });
    },
    onError: (e) => setErr(extractApiError(e, "Receive failed.")),
  });

  const transferMutation = useMutation({
    mutationFn: () =>
      operationsService.transferInventory({
        source_warehouse_id: warehouseId,
        destination_warehouse_id: destWhId,
        product_id: productId,
        quantity: Number(qty),
      }),
    onSuccess: () => {
      setMsg("Inventory transferred.");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
    onError: (e) => setErr(extractApiError(e, "Transfer failed.")),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Inventory & Replenishment</h1>
          <p className="text-sm text-slate-500">
            Real-time stock on hand, reservations, safety stock, reorder point, and EOQ.
          </p>
        </div>
        <Button
          variant={lowStockOnly ? "primary" : "outline"}
          size="sm"
          onClick={() => {
            setLowStockOnly((p) => !p);
            setPage(1);
          }}
        >
          {lowStockOnly ? "Showing Low Stock Only" : "Filter Low Stock"}
        </Button>
      </div>

      <Card className="bg-slate-50 text-xs text-slate-600 dark:bg-slate-900 dark:text-slate-300">
        <strong>Formula Assumptions:</strong> Available = On Hand − Reserved • Inventory Position =
        Available + Incoming POs • Safety Stock = z(1.65) × Daily StdDev × √LeadTime • EOQ = √(2·D·S
        / H) with ordering cost $50 &amp; 20% annual holding cost.
      </Card>

      {msg && <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{msg}</div>}
      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      {canEdit && (
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Stock Movement (Receive / Transfer)</h2>
          <div className="grid gap-3 sm:grid-cols-5">
            <div className="space-y-1">
              <Label>Warehouse</Label>
              <select
                value={warehouseId}
                onChange={(e) => setWarehouseId(e.target.value)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="">Select warehouse</option>
                {warehousesQuery.data?.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label>Product</Label>
              <select
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="">Select product</option>
                {productsQuery.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} — {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label>Quantity</Label>
              <Input type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Transfer To (optional)</Label>
              <select
                value={destWhId}
                onChange={(e) => setDestWhId(e.target.value)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="">Destination warehouse</option>
                {warehousesQuery.data?.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end gap-2">
              <Button
                size="sm"
                variant="primary"
                disabled={!warehouseId || !productId || receiveMutation.isPending}
                onClick={() => receiveMutation.mutate()}
              >
                Receive
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!warehouseId || !destWhId || !productId || transferMutation.isPending}
                onClick={() => transferMutation.mutate()}
              >
                Transfer
              </Button>
            </div>
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-3">Warehouse</th>
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">On Hand</th>
                <th className="py-2 pr-3">Reserved</th>
                <th className="py-2 pr-3">Available</th>
                <th className="py-2 pr-3">Incoming</th>
                <th className="py-2 pr-3">ROP</th>
                <th className="py-2 pr-3">EOQ</th>
                <th className="py-2">Health</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {inventoryQuery.data?.items.map((item) => (
                <tr key={item.id}>
                  <td className="py-2 pr-3">{item.warehouse_name}</td>
                  <td className="py-2 pr-3">
                    <span className="font-mono text-xs text-slate-500">{item.sku}</span>{" "}
                    {item.product_name}
                  </td>
                  <td className="py-2 pr-3">{item.quantity_on_hand}</td>
                  <td className="py-2 pr-3">{item.quantity_reserved}</td>
                  <td className="py-2 pr-3 font-medium">{item.available_stock}</td>
                  <td className="py-2 pr-3">{item.incoming_quantity}</td>
                  <td className="py-2 pr-3">{item.reorder_point}</td>
                  <td className="py-2 pr-3">{item.eoq ?? "N/A"}</td>
                  <td className="py-2">
                    <StatusBadge
                      status={item.is_low_stock ? "high" : item.is_overstock ? "medium" : "active"}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {inventoryQuery.data && (
          <PaginationBar
            page={inventoryQuery.data.page}
            totalPages={inventoryQuery.data.total_pages}
            total={inventoryQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>

      {recsQuery.data && recsQuery.data.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">
            Reorder Recommendations (Manager Approval Required)
          </h2>
          <div className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
            {recsQuery.data.map((r) => (
              <div key={`${r.warehouse_id}-${r.product_id}`} className="flex justify-between py-2">
                <div>
                  <p className="font-medium">
                    {r.sku} — {r.product_name} ({r.warehouse_name})
                  </p>
                  <p className="text-xs text-slate-500">
                    Position: {r.inventory_position} | ROP: {r.reorder_point} | Safety Stock:{" "}
                    {r.safety_stock}
                  </p>
                </div>
                <div className="text-right">
                  <p className="font-semibold text-brand-teal">
                    Suggest +{r.suggested_purchase_quantity} units
                  </p>
                  <p className="text-xs text-slate-500">
                    {r.preferred_supplier_name ?? "No mapped supplier"}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
