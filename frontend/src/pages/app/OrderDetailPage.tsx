import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";

const NEXT_STATUS: Record<string, string> = {
  pending: "confirmed",
  confirmed: "processing",
  processing: "packed",
  packed: "shipped",
  shipped: "delivered",
};

export function OrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { activeRole } = useAuth();
  const canEdit = activeRole !== "demo_viewer" && activeRole !== "data_analyst";
  const queryClient = useQueryClient();

  const [selectedWh, setSelectedWh] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const orderQuery = useQuery({
    queryKey: ["order", id],
    queryFn: () => operationsService.getOrder(id!),
    enabled: Boolean(id),
  });

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const allocateMutation = useMutation({
    mutationFn: () => operationsService.allocateOrder(id!, selectedWh),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["order", id] });
    },
    onError: (e) => setErrorMsg(extractApiError(e, "Allocation failed.")),
  });

  const statusMutation = useMutation({
    mutationFn: (next: string) => operationsService.updateOrderStatus(id!, next),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["order", id] });
    },
    onError: (e) => setErrorMsg(extractApiError(e, "Status update failed.")),
  });

  const cancelMutation = useMutation({
    mutationFn: () => operationsService.cancelOrder(id!),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["order", id] });
    },
    onError: (e) => setErrorMsg(extractApiError(e, "Cancel failed.")),
  });

  const order = orderQuery.data;
  if (orderQuery.isLoading) return <p className="text-sm text-slate-500">Loading order...</p>;
  if (!order) return <p className="text-sm text-red-600">Order not found.</p>;

  const nextStatus = NEXT_STATUS[order.status];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/app/orders" className="text-xs font-medium text-brand-teal hover:underline">
            ← Back to Orders
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">{order.order_number}</h1>
          <p className="text-xs text-slate-500">
            Warehouse: {order.warehouse_name ?? "Unassigned"} • Stock Reserved:{" "}
            {order.is_stock_reserved ? "Yes" : "No"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={order.status} />
          {canEdit && nextStatus && (
            <Button size="sm" variant="primary" onClick={() => statusMutation.mutate(nextStatus)}>
              Advance to {nextStatus}
            </Button>
          )}
          {canEdit && ["pending", "confirmed", "processing", "packed"].includes(order.status) && (
            <Button size="sm" variant="outline" onClick={() => cancelMutation.mutate()}>
              Cancel Order
            </Button>
          )}
        </div>
      </div>

      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      {canEdit && !order.is_stock_reserved && order.status === "pending" && (
        <Card className="flex flex-wrap items-end gap-3">
          <div className="min-w-[220px]">
            <label className="mb-1 block text-xs font-medium">
              Allocate &amp; Reserve Warehouse
            </label>
            <select
              value={selectedWh}
              onChange={(e) => setSelectedWh(e.target.value)}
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
          <Button disabled={!selectedWh} onClick={() => allocateMutation.mutate()}>
            Reserve Stock
          </Button>
        </Card>
      )}

      <Card className="space-y-3">
        <h2 className="text-base font-semibold">Line Items (Total: ${order.total_amount})</h2>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
            <tr>
              <th className="py-2">SKU</th>
              <th className="py-2">Product</th>
              <th className="py-2">Qty</th>
              <th className="py-2">Unit Price</th>
              <th className="py-2">Line Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {order.items.map((i) => (
              <tr key={i.id}>
                <td className="py-2 font-mono text-xs">{i.sku}</td>
                <td className="py-2">{i.product_name}</td>
                <td className="py-2">{i.quantity}</td>
                <td className="py-2">${i.unit_price}</td>
                <td className="py-2 font-medium">${i.line_total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
