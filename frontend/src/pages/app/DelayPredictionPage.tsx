import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { mlService, type DelayPredictResponse } from "@/services/mlService";
import { operationsService } from "@/services/operationsService";

export function DelayPredictionPage() {
  const [shipmentId, setShipmentId] = useState("");
  const [shippingMode, setShippingMode] = useState("Second Class");
  const [scheduledDays, setScheduledDays] = useState("2");
  const [orderRegion, setOrderRegion] = useState("Western Europe");
  const [market, setMarket] = useState("Europe");
  const [orderQty, setOrderQty] = useState("3");
  const [orderValue, setOrderValue] = useState("180");
  const [prediction, setPrediction] = useState<DelayPredictResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const shipmentsQuery = useQuery({
    queryKey: ["shipments-for-delay"],
    queryFn: () => operationsService.listShipments({ page: 1, page_size: 50 }),
  });

  const predictMutation = useMutation({
    mutationFn: () =>
      shipmentId
        ? mlService.predictDelay({ shipment_id: shipmentId })
        : mlService.predictDelay({
            shipping_mode: shippingMode,
            scheduled_shipping_days: Number(scheduledDays),
            order_region: orderRegion,
            market,
            order_quantity: Number(orderQty),
            order_value: Number(orderValue),
          }),
    onSuccess: (data) => {
      setPrediction(data);
      setErr(null);
    },
    onError: (e) => setErr(extractApiError(e, "Prediction failed.")),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Pre-Dispatch Shipment Delay Predictor
        </h1>
        <p className="text-sm text-slate-500">
          Score delay probability before dispatch using strictly pre-dispatch order &amp; route
          features.
        </p>
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <Card className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1 sm:col-span-2">
            <Label>Score Existing Shipment (optional)</Label>
            <select
              value={shipmentId}
              onChange={(e) => setShipmentId(e.target.value)}
              className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Manual Pre-Dispatch Scenario</option>
              {shipmentsQuery.data?.items.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.tracking_number} ({s.shipping_mode})
                </option>
              ))}
            </select>
          </div>
          {!shipmentId && (
            <>
              <div className="space-y-1">
                <Label>Shipping Mode</Label>
                <select
                  value={shippingMode}
                  onChange={(e) => setShippingMode(e.target.value)}
                  className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  {["Standard Class", "Second Class", "First Class", "Same Day"].map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <Label>Scheduled Days</Label>
                <Input
                  type="number"
                  value={scheduledDays}
                  onChange={(e) => setScheduledDays(e.target.value)}
                />
              </div>
            </>
          )}
        </div>

        {!shipmentId && (
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <Label>Order Region</Label>
              <Input value={orderRegion} onChange={(e) => setOrderRegion(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Market</Label>
              <select
                value={market}
                onChange={(e) => setMarket(e.target.value)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {["Europe", "LATAM", "Pacific Asia", "USCA", "Africa"].map((mk) => (
                  <option key={mk} value={mk}>
                    {mk}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label>Order Quantity</Label>
              <Input type="number" value={orderQty} onChange={(e) => setOrderQty(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Order Value ($)</Label>
              <Input
                type="number"
                value={orderValue}
                onChange={(e) => setOrderValue(e.target.value)}
              />
            </div>
          </div>
        )}

        <Button
          variant="primary"
          disabled={predictMutation.isPending}
          onClick={() => predictMutation.mutate()}
        >
          {predictMutation.isPending ? "Scoring..." : "Predict Delay Risk"}
        </Button>
      </Card>

      {prediction && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Prediction Result</h2>
              <StatusBadge status={prediction.risk_level} />
            </div>
            <p className="text-3xl font-bold">
              {(prediction.delay_probability * 100).toFixed(1)}%{" "}
              <span className="text-sm font-normal text-slate-500">delay probability</span>
            </p>
            <p className="text-xs text-slate-500">
              Model: {prediction.model_display_name} (v{prediction.model_version})
            </p>
            <div className="space-y-2 pt-2">
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Contributing Risk Factors (Directional Impact)
              </h3>
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    layout="vertical"
                    data={prediction.top_contributing_factors.map((f, idx) => ({
                      name: `${f.factor}: ${f.value}`,
                      impact:
                        (f.direction === "increases_risk" || f.direction.includes("increase")
                          ? 1
                          : -1) * Math.max(15, 75 - idx * 12),
                    }))}
                    margin={{ left: 10, right: 16 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" hide domain={[-100, 100]} />
                    <YAxis type="category" dataKey="name" width={175} tick={{ fontSize: 10 }} />
                    <ReferenceLine x={0} stroke="#94a3b8" />
                    <Tooltip
                      formatter={(val) => (Number(val) > 0 ? "Raises Risk" : "Lowers Risk")}
                    />
                    <Bar dataKey="impact" radius={3}>
                      {prediction.top_contributing_factors.map((f, idx) => (
                        <Cell
                          key={idx}
                          fill={
                            f.direction === "increases_risk" || f.direction.includes("increase")
                              ? "#DC2626"
                              : "#0D9488"
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {prediction.top_contributing_factors.map((f, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded border border-slate-200 px-3 py-1.5 text-xs dark:border-slate-800"
                >
                  <span>{f.factor}</span>
                  <span className="font-mono font-medium">{f.value}</span>
                </div>
              ))}
            </div>
            <p className="text-xs text-slate-400">{prediction.explanation_disclaimer}</p>
          </Card>

          <Card className="space-y-3">
            <h2 className="text-base font-semibold">Recommended Mitigation Actions</h2>
            <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700 dark:text-slate-300">
              {prediction.recommended_mitigations.map((m, idx) => (
                <li key={idx}>{m}</li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </div>
  );
}
