import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";

export function PurchaseOrdersPage() {
  const { activeRole } = useAuth();
  const canCreate = activeRole === "administrator" || activeRole === "supply_chain_manager";
  const canReceive = canCreate || activeRole === "warehouse_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);
  const [poNumber, setPoNumber] = useState(`PO-${Date.now().toString().slice(-6)}`);
  const [supplierId, setSupplierId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("25");
  const [unitCost, setUnitCost] = useState("15.00");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const poQuery = useQuery({
    queryKey: ["purchase-orders", page],
    queryFn: () => operationsService.listPurchaseOrders(page),
  });
  const suppliersQuery = useQuery({
    queryKey: ["suppliers-select"],
    queryFn: () => operationsService.listSuppliers({ page: 1, page_size: 100 }),
  });
  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });
  const productsQuery = useQuery({
    queryKey: ["products-select-po"],
    queryFn: () => operationsService.listProducts({ page: 1, page_size: 100 }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createPurchaseOrder({
        purchase_order_number: poNumber,
        supplier_id: supplierId,
        warehouse_id: warehouseId,
        items: [
          { product_id: productId, ordered_quantity: Number(qty), unit_cost: Number(unitCost) },
        ],
      }),
    onSuccess: () => {
      setShowCreate(false);
      setPoNumber(`PO-${Date.now().toString().slice(-6)}`);
      setMsg("Purchase order created.");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
    },
    onError: (e) => setErr(extractApiError(e, "Failed to create purchase order.")),
  });

  const receiveFullPo = async (poId: string) => {
    try {
      const detail = await operationsService.getPurchaseOrder(poId);
      const pendingLines = detail.items
        .filter((i) => i.ordered_quantity > i.received_quantity)
        .map((i) => ({
          purchase_order_item_id: i.id,
          received_quantity: i.ordered_quantity - i.received_quantity,
        }));
      if (pendingLines.length === 0) return;
      await operationsService.receivePurchaseOrder(poId, pendingLines);
      setMsg(`Received PO ${detail.purchase_order_number} into warehouse stock.`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
    } catch (e) {
      setErr(extractApiError(e, "Failed to receive purchase order."));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Purchase Orders</h1>
          <p className="text-sm text-slate-500">
            Supplier procurement orders and warehouse receiving into inventory.
          </p>
        </div>
        {canCreate && (
          <Button variant="primary" size="sm" onClick={() => setShowCreate((p) => !p)}>
            <Plus className="h-4 w-4" /> New Purchase Order
          </Button>
        )}
      </div>

      {msg && <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{msg}</div>}
      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      {showCreate && (
        <Card className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <Label>PO Number</Label>
            <Input value={poNumber} onChange={(e) => setPoNumber(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Supplier</Label>
            <select
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
              className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Select supplier</option>
              {suppliersQuery.data?.items.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <Label>Receiving Warehouse</Label>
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
          <div className="flex items-end gap-2">
            <div className="flex-1 space-y-1">
              <Label>Unit Cost</Label>
              <Input
                type="number"
                step="0.01"
                value={unitCost}
                onChange={(e) => setUnitCost(e.target.value)}
              />
            </div>
            <Button
              variant="primary"
              disabled={!supplierId || !warehouseId || !productId || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Create PO
            </Button>
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">PO #</th>
                <th className="py-2 pr-4">Supplier</th>
                <th className="py-2 pr-4">Warehouse</th>
                <th className="py-2 pr-4">Total Cost</th>
                <th className="py-2 pr-4">Status</th>
                {canReceive && <th className="py-2 text-right">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {poQuery.data?.items.map((po) => (
                <tr key={po.id}>
                  <td className="py-2.5 pr-4 font-mono text-xs">{po.purchase_order_number}</td>
                  <td className="py-2.5 pr-4">{po.supplier_name}</td>
                  <td className="py-2.5 pr-4">{po.warehouse_name}</td>
                  <td className="py-2.5 pr-4">${po.total_cost}</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge status={po.status} />
                  </td>
                  {canReceive && (
                    <td className="py-2.5 text-right">
                      {po.status !== "received" && po.status !== "cancelled" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void receiveFullPo(po.id)}
                        >
                          Receive All
                        </Button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {poQuery.data && (
          <PaginationBar
            page={poQuery.data.page}
            totalPages={poQuery.data.total_pages}
            total={poQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
