import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { intelligenceService, type SimulationResult } from "@/services/intelligenceService";

const SCENARIO_OPTIONS = [
  { value: "demand_increase", label: "Demand Increase (%)" },
  { value: "demand_decrease", label: "Demand Decrease (%)" },
  { value: "supplier_unavailable", label: "Primary Supplier Unavailable" },
  { value: "supplier_lead_time_increase", label: "Supplier Lead Time Increase (+Days)" },
  { value: "warehouse_unavailable", label: "Warehouse Unavailable" },
  { value: "transport_cost_increase", label: "Transportation Cost Increase (%)" },
  { value: "fuel_price_increase", label: "Fuel Price Increase (%)" },
  { value: "road_segment_unavailable", label: "Road Corridor Blocked" },
  { value: "inventory_shortage", label: "Inventory Shortage Shock (%)" },
  { value: "vehicle_capacity_decrease", label: "Vehicle Capacity Decrease (%)" },
];

export function SimulatorPage() {
  const queryClient = useQueryClient();
  const [scenarioName, setScenarioName] = useState("Peak Q4 Demand Surge +25%");
  const [scenarioType, setScenarioType] = useState("demand_increase");
  const [percentage, setPercentage] = useState("25");
  const [extraDays, setExtraDays] = useState("5");
  const [activeResult, setActiveResult] = useState<SimulationResult | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const historyQuery = useQuery({
    queryKey: ["simulations"],
    queryFn: intelligenceService.listSimulations,
  });

  const runMutation = useMutation({
    mutationFn: () =>
      intelligenceService.runSimulation({
        scenario_name: scenarioName,
        scenario_type: scenarioType,
        parameters: {
          percentage: Number(percentage),
          extra_days: Number(extraDays),
        },
      }),
    onSuccess: (data) => {
      setActiveResult(data);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["simulations"] });
    },
    onError: (e) => setErr(extractApiError(e, "Simulation failed.")),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">What-If Supply Chain Simulator</h1>
        <p className="text-sm text-slate-500">
          Run non-destructive disruption scenarios against an isolated snapshot of your operational
          data.
        </p>
      </div>

      {err && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <Card className="grid gap-4 sm:grid-cols-4">
        <div className="space-y-1 sm:col-span-2">
          <Label>Scenario Name</Label>
          <Input value={scenarioName} onChange={(e) => setScenarioName(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label>Disruption Type</Label>
          <select
            value={scenarioType}
            onChange={(e) => setScenarioType(e.target.value)}
            className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            {SCENARIO_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-end gap-2">
          {scenarioType === "supplier_lead_time_increase" ? (
            <div className="flex-1 space-y-1">
              <Label>Extra Days</Label>
              <Input
                type="number"
                value={extraDays}
                onChange={(e) => setExtraDays(e.target.value)}
              />
            </div>
          ) : (
            <div className="flex-1 space-y-1">
              <Label>Shock (%)</Label>
              <Input
                type="number"
                value={percentage}
                onChange={(e) => setPercentage(e.target.value)}
              />
            </div>
          )}
          <Button
            variant="primary"
            disabled={!scenarioName || runMutation.isPending}
            onClick={() => runMutation.mutate()}
          >
            {runMutation.isPending ? "Running..." : "Simulate"}
          </Button>
        </div>
      </Card>

      {activeResult && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <p className="text-xs text-slate-500">Baseline Operational Cost</p>
              <p className="text-xl font-bold">
                ${activeResult.results.baseline_cost.toLocaleString()}
              </p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">Simulated Scenario Cost</p>
              <p className="text-xl font-bold text-brand-warning">
                ${activeResult.results.scenario_cost.toLocaleString()}
              </p>
              <p className="text-xs text-slate-500">
                Delta: ${activeResult.results.estimated_cost_increase.toLocaleString()}
              </p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">Affected Orders / Stockouts</p>
              <p className="text-xl font-bold">
                {activeResult.results.affected_order_count} /{" "}
                {activeResult.results.potential_stockouts}
              </p>
            </Card>
            <Card>
              <p className="text-xs text-slate-500">Estimated Delay Impact</p>
              <p className="text-xl font-bold">
                +{activeResult.results.estimated_delay_impact_days} days
              </p>
              <StatusBadge status={activeResult.results.data_nature} />
            </Card>
          </div>

          <Card className="space-y-2">
            <h2 className="text-base font-semibold">Mitigation Recommendations</h2>
            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
              {activeResult.results.recommended_actions.map((act, idx) => (
                <li key={idx}>{act}</li>
              ))}
            </ul>
          </Card>
        </div>
      )}

      <Card className="space-y-3">
        <h2 className="text-base font-semibold">Saved Scenario Runs</h2>
        <div className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
          {historyQuery.data?.map((s) => (
            <div key={s.id ?? s.scenario_name} className="flex items-center justify-between py-2">
              <div>
                <p className="font-medium">{s.scenario_name}</p>
                <p className="text-xs capitalize text-slate-500">
                  {s.scenario_type.replace(/_/g, " ")}
                </p>
              </div>
              <div className="text-right text-xs">
                <p className="font-semibold">
                  ${s.results.baseline_cost} → ${s.results.scenario_cost}
                </p>
                <p className="text-slate-500">
                  Stockouts: {s.results.potential_stockouts} | Impacted:{" "}
                  {s.results.affected_order_count}
                </p>
              </div>
            </div>
          ))}
          {historyQuery.data?.length === 0 && (
            <p className="py-4 text-center text-slate-400">No saved simulations yet.</p>
          )}
        </div>
      </Card>
    </div>
  );
}
