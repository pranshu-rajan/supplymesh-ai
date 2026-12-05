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

export function ShipmentsPage() {
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "logistics_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);
  const [orderId, setOrderId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [tracking, setTracking] = useState(`TRK-${Date.now().toString().slice(-6)}`);
  const [mode, setMode] = useState("Standard Class");
  const [cost, setCost] = useState("25.00");
  const [err, setErr] = useState<string | null>(null);

  const shipmentsQuery = useQuery({
    queryKey: ["shipments", page],
    queryFn: () => operationsService.listShipments({ page, page_size: 20 }),
  });
  const ordersQuery = useQuery({
    queryKey: ["orders-for-ship"],
    queryFn: () => operationsService.listOrders({ page: 1, page_size: 100 }),
  });
  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createShipment({
        order_id: orderId,
        warehouse_id: warehouseId,
        tracking_number: tracking,
        shipping_mode: mode,
        shipping_cost: Number(cost),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setTracking(`TRK-${Date.now().toString().slice(-6)}`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["shipments"] });
    },
    onError: (e) => setErr(extractApiError(e, "Failed to create shipment.")),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Shipments</h1>
          <p className="text-sm text-slate-500">
            Dispatch tracking, shipping modes, and delivery execution.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" onClick={() => setShowCreate((p) => !p)}>
            <Plus className="h-4 w-4" /> Create Shipment
          </Button>
        )}
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      {showCreate && (
        <Card className="grid gap-3 sm:grid-cols-5">
          <div className="space-y-1">
            <Label>Order</Label>
            <select
              value={orderId}
              onChange={(e) => setOrderId(e.target.value)}
              className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Select order</option>
              {ordersQuery.data?.items.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.order_number}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <Label>Origin Warehouse</Label>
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
            <Label>Tracking #</Label>
            <Input value={tracking} onChange={(e) => setTracking(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Shipping Mode</Label>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              {["Standard Class", "Second Class", "First Class", "Same Day"].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end gap-2">
            <div className="flex-1 space-y-1">
              <Label>Cost ($)</Label>
              <Input
                type="number"
                step="0.01"
                value={cost}
                onChange={(e) => setCost(e.target.value)}
              />
            </div>
            <Button
              variant="primary"
              disabled={!orderId || !warehouseId || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Save
            </Button>
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">Tracking #</th>
                <th className="py-2 pr-4">Order</th>
                <th className="py-2 pr-4">Origin</th>
                <th className="py-2 pr-4">Mode</th>
                <th className="py-2 pr-4">Cost</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {shipmentsQuery.data?.items.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-4 font-mono text-xs">
                    <Link to={`/app/shipments/${s.id}`} className="text-brand-teal hover:underline">
                      {s.tracking_number}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-4">{s.order_number ?? s.order_id}</td>
                  <td className="py-2.5 pr-4">{s.warehouse_name ?? "-"}</td>
                  <td className="py-2.5 pr-4">{s.shipping_mode}</td>
                  <td className="py-2.5 pr-4">${s.shipping_cost}</td>
                  <td className="py-2.5">
                    <StatusBadge status={s.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {shipmentsQuery.data && (
          <PaginationBar
            page={shipmentsQuery.data.page}
            totalPages={shipmentsQuery.data.total_pages}
            total={shipmentsQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
