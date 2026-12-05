import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { operationsService } from "@/services/operationsService";
import {
  optimizationService,
  type WarehouseAllocationResponse,
} from "@/services/optimizationService";

export function WarehouseAllocationPage() {
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("40");
  const [destLat, setDestLat] = useState("40.7128");
  const [destLon, setDestLon] = useState("-74.006");
  const [allowSplitting, setAllowSplitting] = useState(true);
  const [result, setResult] = useState<WarehouseAllocationResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["products-alloc"],
    queryFn: () => operationsService.listProducts({ page: 1, page_size: 100 }),
  });

  const allocMutation = useMutation({
    mutationFn: () =>
      optimizationService.allocateWarehouse({
        product_id: productId,
        requested_quantity: Number(quantity),
        dest_latitude: Number(destLat),
        dest_longitude: Number(destLon),
        allow_splitting: allowSplitting,
      }),
    onSuccess: (data) => {
      setResult(data);
      setErr(null);
    },
    onError: (e) => setErr(extractApiError(e, "Allocation optimization failed.")),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Warehouse Allocation Optimizer</h1>
        <p className="text-sm text-slate-500">
          Compare Greedy baseline vs Mixed-Integer Linear Programming (SciPy HiGHS) across stock and
          distance.
        </p>
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <Card className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1 sm:col-span-2">
            <Label>Product SKU</Label>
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
            <Label>Order Quantity</Label>
            <Input
              type="number"
              min={1}
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={allowSplitting}
                onChange={(e) => setAllowSplitting(e.target.checked)}
              />
              <span>Allow order splitting across warehouses</span>
            </label>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <Label>Destination Latitude</Label>
            <Input value={destLat} onChange={(e) => setDestLat(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Destination Longitude</Label>
            <Input value={destLon} onChange={(e) => setDestLon(e.target.value)} />
          </div>
          <div className="flex items-end">
            <Button
              className="w-full"
              variant="primary"
              disabled={!productId || allocMutation.isPending}
              onClick={() => allocMutation.mutate()}
            >
              {allocMutation.isPending ? "Optimizing..." : "Compute Optimal Allocation"}
            </Button>
          </div>
        </div>
      </Card>

      {result && (
        <div className="grid gap-6 lg:grid-cols-2">
          {[
            { label: "Greedy Baseline", data: result.greedy_baseline },
            { label: "MILP Optimized (HiGHS)", data: result.optimized_milp },
          ].map(({ label, data }) => (
            <Card key={label} className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">{label}</h2>
                <span className="text-sm font-bold text-brand-teal">
                  Est. Cost: ${data.estimated_total_cost}
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Allocated: {data.allocated_quantity}/{data.requested_quantity} • Unfulfilled:{" "}
                {data.unfulfilled_quantity} • Splitting:{" "}
                {data.order_splitting_allowed ? "Allowed" : "Single Warehouse"}
              </p>
              <p className="text-xs text-slate-600 dark:text-slate-300">{data.reasoning}</p>
              <div className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
                {data.assignments.map((a) => (
                  <div key={a.warehouse_id} className="flex justify-between py-2">
                    <div>
                      <p className="font-medium">
                        {a.warehouse_name} ({a.warehouse_code})
                      </p>
                      <p className="text-xs text-slate-500">
                        {a.distance_km} km • ${a.unit_cost}/unit
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold">{a.allocated_quantity} units</p>
                      <p className="text-xs text-slate-500">${a.total_cost}</p>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
