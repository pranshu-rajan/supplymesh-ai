import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus } from "lucide-react";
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
import { downloadCsvFile } from "@/utils/download";

export function OrdersPage() {
  const { activeRole } = useAuth();
  const canEdit =
    activeRole === "administrator" ||
    activeRole === "supply_chain_manager" ||
    activeRole === "warehouse_manager";
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [orderNumber, setOrderNumber] = useState(`ORD-${Date.now().toString().slice(-6)}`);
  const [warehouseId, setWarehouseId] = useState("");
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("1");
  const [reserveStock, setReserveStock] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const ordersQuery = useQuery({
    queryKey: ["orders", page, statusFilter],
    queryFn: () =>
      operationsService.listOrders({
        page,
        page_size: 20,
        status: statusFilter || undefined,
      }),
  });

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const productsQuery = useQuery({
    queryKey: ["products-for-orders"],
    queryFn: () => operationsService.listProducts({ page: 1, page_size: 100 }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createOrder({
        order_number: orderNumber,
        warehouse_id: warehouseId || null,
        reserve_stock: Boolean(warehouseId && reserveStock),
        items: [{ product_id: productId, quantity: Number(qty) }],
      }),
    onSuccess: () => {
      setShowCreate(false);
      setOrderNumber(`ORD-${Date.now().toString().slice(-6)}`);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Order creation failed.")),
  });

  const handleExport = async () => {
    const csv = await operationsService.exportOrdersCsv();
    downloadCsvFile("supplymesh-orders.csv", csv);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Customer Orders</h1>
          <p className="text-sm text-slate-500">
            Transactional order lifecycle with atomic warehouse stock reservation.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={handleExport}>
            <Download className="h-4 w-4" /> Export CSV
          </Button>
          {canEdit && (
            <Button variant="primary" size="sm" onClick={() => setShowCreate((p) => !p)}>
              <Plus className="h-4 w-4" /> Create Order
            </Button>
          )}
        </div>
      </div>

      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      {showCreate && (
        <Card className="space-y-4">
          <h2 className="text-base font-semibold">New Customer Order</h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <Label>Order Number</Label>
              <Input value={orderNumber} onChange={(e) => setOrderNumber(e.target.value)} />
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
                    {p.sku} — {p.name} (${p.unit_price})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label>Quantity</Label>
              <Input type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Warehouse (optional)</Label>
              <select
                value={warehouseId}
                onChange={(e) => setWarehouseId(e.target.value)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="">Unassigned</option>
                {warehousesQuery.data?.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={reserveStock}
                onChange={(e) => setReserveStock(e.target.checked)}
                disabled={!warehouseId}
              />
              <span>Reserve stock immediately upon creation</span>
            </label>
            <Button
              variant="primary"
              disabled={!orderNumber || !productId || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Submit Order
            </Button>
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Statuses</option>
            {[
              "pending",
              "confirmed",
              "processing",
              "packed",
              "shipped",
              "delivered",
              "cancelled",
            ].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">Order #</th>
                <th className="py-2 pr-4">Date</th>
                <th className="py-2 pr-4">Warehouse</th>
                <th className="py-2 pr-4">Total</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {ordersQuery.data?.items.map((o) => (
                <tr key={o.id}>
                  <td className="py-2.5 pr-4 font-medium">
                    <Link to={`/app/orders/${o.id}`} className="text-brand-teal hover:underline">
                      {o.order_number}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-slate-500">
                    {o.order_date.slice(0, 10)}
                  </td>
                  <td className="py-2.5 pr-4">{o.warehouse_name ?? "Unassigned"}</td>
                  <td className="py-2.5 pr-4">${o.total_amount}</td>
                  <td className="py-2.5">
                    <StatusBadge status={o.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {ordersQuery.data && (
          <PaginationBar
            page={ordersQuery.data.page}
            totalPages={ordersQuery.data.total_pages}
            total={ordersQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
