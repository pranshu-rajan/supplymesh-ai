import "leaflet/dist/leaflet.css";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CloudRain, Search } from "lucide-react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMapEvents,
} from "react-leaflet";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { intelService, type GeocodeResult } from "@/services/intelService";
import { operationsService } from "@/services/operationsService";
import {
  optimizationService,
  type RouteOptimizeResponse,
  type RouteStopPayload,
} from "@/services/optimizationService";

const ROUTE_COLORS = ["#0D9488", "#2563EB", "#F59E0B", "#DC2626", "#7C3AED"];

function MapClickStopPicker({ onPick }: { onPick: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(4)), Number(e.latlng.lng.toFixed(4)));
    },
  });
  return null;
}

const DEFAULT_STOPS: RouteStopPayload[] = [
  {
    stop_id: "STOP-1",
    label: "Manhattan Hub",
    latitude: 40.758,
    longitude: -73.9855,
    demand_kg: 450,
  },
  {
    stop_id: "STOP-2",
    label: "Brooklyn Retail",
    latitude: 40.6782,
    longitude: -73.9442,
    demand_kg: 620,
  },
  {
    stop_id: "STOP-3",
    label: "Queens Depot",
    latitude: 40.7282,
    longitude: -73.7949,
    demand_kg: 380,
  },
  {
    stop_id: "STOP-4",
    label: "Jersey City",
    latitude: 40.7178,
    longitude: -74.0431,
    demand_kg: 510,
  },
];

export function RouteOptimizerPage() {
  const [warehouseId, setWarehouseId] = useState("");
  const [stops, setStops] = useState<RouteStopPayload[]>(DEFAULT_STOPS);
  const [newLabel, setNewLabel] = useState("");
  const [newLat, setNewLat] = useState("40.82");
  const [newLon, setNewLon] = useState("-73.92");
  const [newDemand, setNewDemand] = useState("300");
  const [blockFirstLeg, setBlockFirstLeg] = useState(false);
  const [geoQuery, setGeoQuery] = useState("");
  const [geoHits, setGeoHits] = useState<GeocodeResult[]>([]);
  const [result, setResult] = useState<RouteOptimizeResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const selectedDepot = warehousesQuery.data?.find((w) => w.id === warehouseId);
  const depotWeatherQuery = useQuery({
    queryKey: ["depot-weather", selectedDepot?.id],
    queryFn: () => intelService.getPointWeather(selectedDepot!.latitude, selectedDepot!.longitude),
    enabled: Boolean(selectedDepot),
  });

  const handleGeocode = async () => {
    if (geoQuery.trim().length < 2) return;
    try {
      const res = await intelService.geocode(geoQuery.trim());
      setGeoHits(res.results);
    } catch {
      setGeoHits([]);
    }
  };

  const vehiclesQuery = useQuery({
    queryKey: ["vehicles"],
    queryFn: optimizationService.listVehicles,
  });

  const optimizeMutation = useMutation({
    mutationFn: () =>
      optimizationService.optimizeRoutes({
        warehouse_id: warehouseId,
        stops,
        blocked_stop_pairs: blockFirstLeg ? [[0, 1]] : [],
      }),
    onSuccess: (data) => {
      setResult(data);
      setErr(null);
    },
    onError: (e) => setErr(extractApiError(e, "Route optimization failed.")),
  });

  const addStop = () => {
    if (!newLabel.trim()) return;
    setStops((prev) => [
      ...prev,
      {
        stop_id: `STOP-${prev.length + 1}`,
        label: newLabel.trim(),
        latitude: Number(newLat),
        longitude: Number(newLon),
        demand_kg: Number(newDemand),
      },
    ]);
    setNewLabel("");
  };

  const center: [number, number] = result
    ? [result.depot_latitude, result.depot_longitude]
    : [40.7357, -74.1724];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Intelligent Route Optimizer</h1>
        <p className="text-sm text-slate-500">
          Compare Nearest-Neighbor baseline against Google OR-Tools Capacitated Vehicle Routing.
        </p>
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <Card className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <Label>Origin Warehouse Depot</Label>
            <select
              value={warehouseId}
              onChange={(e) => setWarehouseId(e.target.value)}
              className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Select warehouse depot</option>
              {warehousesQuery.data?.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name} ({w.city})
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={blockFirstLeg}
                onChange={(e) => setBlockFirstLeg(e.target.checked)}
              />
              <span>Simulate road blockage on Depot → Stop 1</span>
            </label>
          </div>
          <div className="flex items-end justify-between gap-2">
            <span className="text-xs text-slate-500">
              Active fleet: {vehiclesQuery.data?.length ?? 0} vehicle(s)
            </span>
            <Button
              variant="primary"
              disabled={!warehouseId || stops.length === 0 || optimizeMutation.isPending}
              onClick={() => optimizeMutation.mutate()}
            >
              {optimizeMutation.isPending ? "Solving VRP..." : "Optimize Routes"}
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 pt-3 dark:border-slate-800">
          <Input
            placeholder="Search city or port to auto-fill coordinates (e.g. Hoboken, NJ)..."
            value={geoQuery}
            onChange={(e) => setGeoQuery(e.target.value)}
            className="max-w-sm text-xs"
          />
          <Button type="button" variant="outline" size="sm" onClick={handleGeocode}>
            <Search className="h-3.5 w-3.5" /> Lookup Place
          </Button>
          {depotWeatherQuery.data && depotWeatherQuery.data.status === "live" && (
            <span className="ml-auto inline-flex items-center gap-1.5 rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-800 dark:bg-slate-950">
              <CloudRain className="h-3.5 w-3.5 text-brand-blue" />
              Depot Weather: {depotWeatherQuery.data.condition} (
              {depotWeatherQuery.data.temperature_c}°C)
              <StatusBadge status={depotWeatherQuery.data.severity} />
            </span>
          )}
        </div>

        {geoHits.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs">
            {geoHits.map((g, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  setNewLabel(g.city || g.label.split(",")[0]);
                  setNewLat(String(g.latitude));
                  setNewLon(String(g.longitude));
                  setGeoHits([]);
                }}
                className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 hover:border-brand-teal dark:border-slate-700 dark:bg-slate-900"
              >
                {g.label} ({g.latitude.toFixed(3)}, {g.longitude.toFixed(3)})
              </button>
            ))}
          </div>
        )}

        <div className="grid gap-2 border-t border-slate-200 pt-3 sm:grid-cols-5 dark:border-slate-800">
          <Input
            placeholder="Stop label"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
          />
          <Input
            type="number"
            step="0.001"
            value={newLat}
            onChange={(e) => setNewLat(e.target.value)}
          />
          <Input
            type="number"
            step="0.001"
            value={newLon}
            onChange={(e) => setNewLon(e.target.value)}
          />
          <Input type="number" value={newDemand} onChange={(e) => setNewDemand(e.target.value)} />
          <Button variant="outline" onClick={addStop}>
            Add Stop ({stops.length})
          </Button>
        </div>
      </Card>

      {result && (
        <>
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <p className="text-xs text-slate-500">Baseline Distance</p>
              <p className="text-xl font-bold">{result.baseline.total_distance_km} km</p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">OR-Tools Distance</p>
              <p className="text-xl font-bold text-brand-teal">
                {result.optimized.total_distance_km} km
              </p>
              <p className="text-xs text-slate-500">Savings: {result.distance_savings_pct}%</p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">Estimated Cost</p>
              <p className="text-xl font-bold">${result.optimized.estimated_cost}</p>
              <p className="text-xs text-slate-500">
                Fuel: {result.optimized.estimated_fuel_litres} L
              </p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">Solver Status</p>
              <div className="mt-1">
                <StatusBadge status={result.optimized.solver_status} />
              </div>
              <p className="mt-1 text-xs text-slate-500">
                Vehicles: {result.optimized.vehicles_used} | Avg Util:{" "}
                {result.optimized.avg_vehicle_utilization_pct}%
              </p>
            </Card>
          </div>

          <div className="rounded-md border border-slate-200 bg-white px-4 py-2 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
            {result.distance_disclaimer}
          </div>

          <Card className="overflow-hidden p-0">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2 text-xs text-slate-500 dark:border-slate-800">
              <span>
                Source:{" "}
                <strong className="font-mono text-slate-700 dark:text-slate-200">
                  {result.optimized.distance_source}
                </strong>
              </span>
              <span>Click anywhere on the map to pre-fill next stop coordinates</span>
            </div>
            <div className="h-96 w-full">
              <MapContainer center={center} zoom={10} style={{ height: "100%", width: "100%" }}>
                <MapClickStopPicker
                  onPick={(lat, lon) => {
                    setNewLat(String(lat));
                    setNewLon(String(lon));
                  }}
                />
                <TileLayer
                  attribution="&copy; OpenStreetMap contributors"
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <CircleMarker
                  center={[result.depot_latitude, result.depot_longitude]}
                  radius={9}
                  pathOptions={{ color: "#0F172A", fillColor: "#0F172A", fillOpacity: 0.9 }}
                >
                  <Popup>Depot: {result.warehouse_name}</Popup>
                </CircleMarker>

                {result.optimized.routes.map((route, rIdx) => {
                  const color = ROUTE_COLORS[rIdx % ROUTE_COLORS.length];
                  const fallbackPositions: [number, number][] = [
                    [result.depot_latitude, result.depot_longitude],
                    ...route.stops.map((st) => [st.latitude, st.longitude] as [number, number]),
                    [result.depot_latitude, result.depot_longitude],
                  ];
                  const positions =
                    route.road_geometry && route.road_geometry.length > 1
                      ? route.road_geometry
                      : fallbackPositions;
                  return (
                    <div key={route.vehicle_id}>
                      <Polyline positions={positions} pathOptions={{ color, weight: 4 }} />
                      {route.stops.map((st, sIdx) => (
                        <CircleMarker
                          key={st.stop_id}
                          center={[st.latitude, st.longitude]}
                          radius={6}
                          pathOptions={{ color, fillColor: color, fillOpacity: 0.85 }}
                        >
                          <Popup>
                            {route.vehicle_code} • Stop #{sIdx + 1}: {st.label} ({st.demand_kg} kg)
                            {route.road_distance_km ? ` • Road: ${route.road_distance_km} km` : ""}
                          </Popup>
                        </CircleMarker>
                      ))}
                    </div>
                  );
                })}
              </MapContainer>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
