import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { mlService, type ForecastPredictResponse } from "@/services/mlService";
import { operationsService } from "@/services/operationsService";
import { downloadCsvFile } from "@/utils/download";

export function ForecastingPage() {
  const [productId, setProductId] = useState("");
  const [horizonDays, setHorizonDays] = useState<7 | 30 | 90>(30);
  const [result, setResult] = useState<ForecastPredictResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["products-forecast"],
    queryFn: () => operationsService.listProducts({ page: 1, page_size: 100 }),
  });

  const predictMutation = useMutation({
    mutationFn: () => mlService.predictDemand({ product_id: productId, horizon_days: horizonDays }),
    onSuccess: (data) => {
      setResult(data);
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Forecast generation failed.")),
  });

  const chartData = useMemo(() => {
    if (!result) return [];
    const histPts = result.history.map((h) => ({
      date: h.date,
      observed: h.observed_quantity,
      predicted: null as number | null,
      interval: null as [number, number] | null,
    }));
    const fcPts = result.forecasts.map((f) => ({
      date: f.forecast_date,
      observed: null as number | null,
      predicted: f.predicted_quantity,
      interval:
        f.lower_bound !== null && f.upper_bound !== null
          ? ([f.lower_bound, f.upper_bound] as [number, number])
          : null,
    }));
    return [...histPts, ...fcPts];
  }, [result]);

  const handleDownload = () => {
    if (!result) return;
    const header = "forecast_date,predicted_quantity,lower_bound,upper_bound";
    const rows = result.forecasts.map(
      (f) =>
        `${f.forecast_date},${f.predicted_quantity},${f.lower_bound ?? ""},${f.upper_bound ?? ""}`
    );
    downloadCsvFile(
      `${result.sku}-forecast-${result.horizon_days}d.csv`,
      [header, ...rows].join("\n")
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Demand Forecasting</h1>
          <p className="text-sm text-slate-500">
            Generate 7-, 30-, or 90-day observed sales forecasts using the validated DataCo ML
            pipeline.
          </p>
        </div>
        {result && (
          <Button variant="outline" size="sm" onClick={handleDownload}>
            <Download className="h-4 w-4" /> Download Forecast CSV
          </Button>
        )}
      </div>

      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      <Card className="grid gap-4 sm:grid-cols-4">
        <div className="space-y-1 sm:col-span-2">
          <Label>Product SKU</Label>
          <select
            value={productId}
            onChange={(e) => setProductId(e.target.value)}
            className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">Select product to forecast</option>
            {productsQuery.data?.items.map((p) => (
              <option key={p.id} value={p.id}>
                {p.sku} — {p.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label>Forecast Horizon</Label>
          <select
            value={horizonDays}
            onChange={(e) => setHorizonDays(Number(e.target.value) as 7 | 30 | 90)}
            className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value={7}>7 Days</option>
            <option value={30}>30 Days</option>
            <option value={90}>90 Days</option>
          </select>
        </div>
        <div className="flex items-end">
          <Button
            className="w-full"
            variant="primary"
            disabled={!productId || predictMutation.isPending}
            onClick={() => predictMutation.mutate()}
          >
            {predictMutation.isPending ? "Forecasting..." : "Run Forecast"}
          </Button>
        </div>
      </Card>

      {result && (
        <>
          <Card className="space-y-2 text-xs text-slate-600 dark:text-slate-300">
            <p>
              <strong>Model:</strong> {result.model_name} (v{result.model_version}) •{" "}
              <strong>History Basis:</strong> {result.history_basis.replace(/_/g, " ")}
            </p>
            <p>{result.note}</p>
          </Card>

          <Card className="space-y-3">
            <h2 className="text-base font-semibold">
              Historical vs Predicted Observed Sales ({result.sku})
            </h2>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Area
                    type="monotone"
                    dataKey="interval"
                    name="95% Prediction Interval"
                    fill="#93C5FD"
                    stroke="none"
                    fillOpacity={0.3}
                  />
                  <Line
                    type="monotone"
                    dataKey="observed"
                    name="Observed Sales"
                    stroke="#0F172A"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="predicted"
                    name="Forecast"
                    stroke="#0D9488"
                    strokeWidth={2}
                    dot={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
