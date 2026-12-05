import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CloudRain, MapPin, Plus } from "lucide-react";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { intelService } from "@/services/intelService";
import { operationsService } from "@/services/operationsService";
import type { NearestWarehouse } from "@/types/operations";

export function WarehousesPage() {
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "warehouse_manager";
  const queryClient = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [city, setCity] = useState("");
  const [country, setCountry] = useState("");
  const [lat, setLat] = useState("19.076");
  const [lon, setLon] = useState("72.8777");
  const [capacity, setCapacity] = useState("2500");

  const [probeLat, setProbeLat] = useState("18.5204");
  const [probeLon, setProbeLon] = useState("73.8567");
  const [nearest, setNearest] = useState<NearestWarehouse[]>([]);
  const [selectedWhId, setSelectedWhId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const whWeatherQuery = useQuery({
    queryKey: ["warehouses-weather"],
    queryFn: intelService.getWarehousesWeather,
    enabled: (warehousesQuery.data?.length ?? 0) > 0,
  });

  const whInventoryQuery = useQuery({
    queryKey: ["warehouse-inventory", selectedWhId],
    queryFn: () => operationsService.getWarehouseInventory(selectedWhId!),
    enabled: Boolean(selectedWhId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      operationsService.createWarehouse({
        name,
        warehouse_code: code,
        city,
        country,
        latitude: Number(lat),
        longitude: Number(lon),
        storage_capacity_m3: Number(capacity),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setName("");
      setCode("");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["warehouses"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Failed to create warehouse.")),
  });

  const runNearestSearch = async () => {
    const res = await operationsService.findNearestWarehouses(Number(probeLat), Number(probeLon));
    setNearest(res);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Warehouses</h1>
          <p className="text-sm text-slate-500">
            Storage capacity, utilization, and PostGIS nearest-warehouse lookup.
          </p>
        </div>
        {canEdit && (
          <Button size="sm" variant="primary" onClick={() => setShowCreate((p) => !p)}>
            <Plus className="h-4 w-4" /> Add Warehouse
          </Button>
        )}
      </div>

      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      {showCreate && (
        <Card className="space-y-4">
          <h2 className="text-base font-semibold">New Warehouse</h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <Label>Code</Label>
              <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="WH-01" />
            </div>
            <div className="space-y-1">
              <Label>Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>City</Label>
              <Input value={city} onChange={(e) => setCity(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Country</Label>
              <Input value={country} onChange={(e) => setCountry(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Latitude</Label>
              <Input
                type="number"
                step="0.0001"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label>Longitude</Label>
              <Input
                type="number"
                step="0.0001"
                value={lon}
                onChange={(e) => setLon(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label>Capacity (m³)</Label>
              <Input type="number" value={capacity} onChange={(e) => setCapacity(e.target.value)} />
            </div>
            <div className="flex items-end">
              <Button
                className="w-full"
                variant="primary"
                disabled={!name || !code || createMutation.isPending}
                onClick={() => createMutation.mutate()}
              >
                Save Warehouse
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Nearest Warehouse Spatial Lookup */}
      <Card className="space-y-3">
        <div className="flex items-center gap-2 text-base font-semibold">
          <MapPin className="h-4 w-4 text-brand-teal" />
          <span>Spatial Nearest-Warehouse Query (PostGIS ST_Distance)</span>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-36 space-y-1">
            <Label>Destination Lat</Label>
            <Input value={probeLat} onChange={(e) => setProbeLat(e.target.value)} />
          </div>
          <div className="w-36 space-y-1">
            <Label>Destination Lon</Label>
            <Input value={probeLon} onChange={(e) => setProbeLon(e.target.value)} />
          </div>
          <Button variant="outline" onClick={runNearestSearch}>
            Find Nearest Warehouses
          </Button>
        </div>
        {nearest.length > 0 && (
          <div className="grid gap-2 pt-2 sm:grid-cols-3">
            {nearest.map((n) => (
              <div
                key={n.warehouse_id}
                className="rounded-md border border-slate-200 p-3 text-sm dark:border-slate-800"
              >
                <p className="font-medium">
                  {n.name} ({n.warehouse_code})
                </p>
                <p className="text-xs text-slate-500">
                  {n.city}, {n.country} • <strong>{n.distance_km} km</strong> ({n.distance_method})
                </p>
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {warehousesQuery.data?.map((w) => {
          const wx = whWeatherQuery.data?.find((item) => item.warehouse_id === w.id)?.weather;
          return (
            <Card key={w.id} className="space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-mono text-xs text-slate-500">{w.warehouse_code}</p>
                  <h2 className="text-lg font-semibold">{w.name}</h2>
                  <p className="text-xs text-slate-500">
                    {w.city}, {w.country}
                  </p>
                </div>
                <StatusBadge status={w.operating_status} />
              </div>

              {wx && wx.status === "live" && (
                <div className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-800 dark:bg-slate-950">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <CloudRain className="h-3.5 w-3.5 text-brand-blue" />
                    {wx.condition} •{" "}
                    <span className="font-mono tabular-nums">{wx.temperature_c}°C</span>
                  </span>
                  <StatusBadge status={wx.severity} />
                </div>
              )}

              <div className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <span>Capacity Utilization</span>
                  <span className="font-mono font-medium tabular-nums">{w.utilization_pct}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full bg-brand-teal"
                    style={{ width: `${Math.min(100, w.utilization_pct)}%` }}
                  />
                </div>
                <p className="text-slate-500">
                  Units On Hand: {w.total_units_on_hand} • Low-Stock SKUs: {w.low_stock_count}
                </p>
              </div>

              <Button
                variant="outline"
                size="sm"
                className="w-full"
                onClick={() => setSelectedWhId(w.id)}
              >
                Inspect Stock Levels
              </Button>
            </Card>
          );
        })}
      </div>

      {selectedWhId && (
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Warehouse Inventory Detail</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="py-2">SKU</th>
                  <th className="py-2">Product</th>
                  <th className="py-2">On Hand</th>
                  <th className="py-2">Reserved</th>
                  <th className="py-2">Available</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {whInventoryQuery.data?.map((item) => (
                  <tr key={item.product_id}>
                    <td className="py-2 font-mono text-xs">{item.sku}</td>
                    <td className="py-2">{item.product_name}</td>
                    <td className="py-2">{item.quantity_on_hand}</td>
                    <td className="py-2">{item.quantity_reserved}</td>
                    <td className="py-2 font-medium">{item.available_stock}</td>
                  </tr>
                ))}
                {whInventoryQuery.data?.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-4 text-center text-slate-400">
                      No stock recorded in this warehouse.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
