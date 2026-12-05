import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Link } from "react-router-dom";
import { KpiCard } from "@/components/shared/KpiCard";
import { KpiSkeleton } from "@/components/shared/Skeleton";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/useAuth";
import { intelService } from "@/services/intelService";
import { operationsService } from "@/services/operationsService";

const CHART_COLORS = ["#0D9488", "#2563EB", "#F59E0B", "#DC2626", "#64748B"];
const DISPLAY_CURRENCIES = ["USD", "EUR", "GBP", "INR", "JPY", "CAD", "SGD"];

export function DashboardPage() {
  const { activeMembership } = useAuth();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [region, setRegion] = useState("");
  const [displayCurrency, setDisplayCurrency] = useState("USD");

  const filterParams = {
    start_date: startDate || undefined,
    end_date: endDate || undefined,
    warehouse_id: warehouseId || undefined,
    region: region || undefined,
  };

  const warehousesQuery = useQuery({
    queryKey: ["warehouses"],
    queryFn: operationsService.listWarehouses,
  });

  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary", filterParams],
    queryFn: () => operationsService.getDashboardSummary(filterParams),
  });

  const trendsQuery = useQuery({
    queryKey: ["dashboard-trends", filterParams],
    queryFn: () => operationsService.getDashboardTrends(filterParams),
  });

  const deliveryQuery = useQuery({
    queryKey: ["dashboard-delivery-perf"],
    queryFn: operationsService.getDeliveryPerformance,
  });

  const riskQuery = useQuery({
    queryKey: ["dashboard-inventory-risk"],
    queryFn: operationsService.getInventoryRisk,
  });

  const recsQuery = useQuery({
    queryKey: ["dashboard-recommendations"],
    queryFn: operationsService.getDashboardRecommendations,
  });

  const fxQuery = useQuery({
    queryKey: ["fx-rates", "USD"],
    queryFn: () => intelService.getFxRates("USD"),
    enabled: Boolean(activeMembership),
  });

  const fxRate = fxQuery.data?.rates?.[displayCurrency] ?? 1;
  const formatMoney = (val: number) =>
    new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: displayCurrency,
      maximumFractionDigits: 0,
    }).format(val * fxRate);

  const s = summaryQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Executive Dashboard</h1>
          <p className="text-sm text-slate-500">
            Live SQL-aggregated KPIs across orders, inventory, fulfillment, and supplier lead times.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Display currency"
            value={displayCurrency}
            onChange={(e) => setDisplayCurrency(e.target.value)}
            className="h-8 rounded-md border border-slate-300 bg-white px-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {DISPLAY_CURRENCIES.map((c) => (
              <option key={c} value={c}>
                FX: {c}
              </option>
            ))}
          </select>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setStartDate("");
              setEndDate("");
              setWarehouseId("");
              setRegion("");
            }}
          >
            Reset Filters
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card className="grid gap-3 sm:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="dash-start">
            Start Date
          </label>
          <Input
            id="dash-start"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="dash-end">
            End Date
          </label>
          <Input
            id="dash-end"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="dash-wh">
            Warehouse
          </label>
          <select
            id="dash-wh"
            value={warehouseId}
            onChange={(e) => setWarehouseId(e.target.value)}
            className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Warehouses</option>
            {warehousesQuery.data?.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="dash-region">
            Customer Region
          </label>
          <Input
            id="dash-region"
            placeholder="e.g. West Europe"
            value={region}
            onChange={(e) => setRegion(e.target.value)}
          />
        </div>
      </Card>

      {summaryQuery.isLoading ? (
        <KpiSkeleton count={8} />
      ) : summaryQuery.isError ? (
        <Card className="border-red-200 bg-red-50 text-sm text-red-700">
          Failed to load dashboard summary. Verify backend connectivity.
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Total Orders"
              value={s?.total_orders ?? 0}
              formula={s?.kpi_formulas.total_orders}
            />
            <KpiCard
              title="Total Revenue"
              value={formatMoney(s?.total_revenue ?? 0)}
              formula={s?.kpi_formulas.total_revenue}
              accent="teal"
            />
            <KpiCard
              title="Gross Profit"
              value={formatMoney(s?.gross_profit ?? 0)}
              formula={s?.kpi_formulas.gross_profit}
              accent="teal"
            />
            <KpiCard title="Active Shipments" value={s?.active_shipments ?? 0} />
            <KpiCard
              title="On-Time Delivery"
              value={
                s?.on_time_delivery_rate !== null && s?.on_time_delivery_rate !== undefined
                  ? `${s.on_time_delivery_rate}%`
                  : null
              }
              subtitle={
                s?.delayed_delivery_rate !== null && s?.delayed_delivery_rate !== undefined
                  ? `Delayed: ${s.delayed_delivery_rate}%`
                  : "Awaiting completed deliveries"
              }
            />
            <KpiCard
              title="At-Risk Shipments"
              value={s?.at_risk_shipments ?? 0}
              accent={(s?.at_risk_shipments ?? 0) > 0 ? "warning" : "default"}
            />
            <KpiCard
              title="Inventory Value"
              value={formatMoney(s?.total_inventory_value ?? 0)}
              subtitle={`Below Reorder: ${s?.products_below_reorder_level ?? 0} | Stockouts: ${s?.projected_stockouts ?? 0}`}
              accent={(s?.projected_stockouts ?? 0) > 0 ? "danger" : "default"}
            />
            <KpiCard
              title="Avg Lead Time / Turnover"
              value={
                s?.avg_supplier_lead_time !== null && s?.avg_supplier_lead_time !== undefined
                  ? `${s.avg_supplier_lead_time}d`
                  : null
              }
              subtitle={`Turnover: ${s?.inventory_turnover ?? "N/A"} | Avg Ship: ${s?.avg_shipping_cost !== null && s?.avg_shipping_cost !== undefined ? `${formatMoney(s.avg_shipping_cost)}` : "N/A"}`}
            />
          </div>

          {s?.data_notes && s.data_notes.length > 0 && (
            <div className="rounded-md border border-slate-200 bg-white px-4 py-2 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
              <strong>Data Completeness Notes:</strong> {s.data_notes.join(" • ")}
            </div>
          )}
        </>
      )}

      {/* Charts Row 1 */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Historical Revenue Trend</h2>
          <div className="h-64">
            {trendsQuery.data?.revenue_series.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendsQuery.data.revenue_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="revenue" stroke="#0D9488" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                No order revenue data recorded yet.
              </div>
            )}
          </div>
        </Card>

        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Actual vs Forecast Demand</h2>
          <div className="h-64">
            {trendsQuery.data?.demand_series.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendsQuery.data.demand_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="observed_demand"
                    name="Observed"
                    stroke="#0F172A"
                    strokeWidth={2}
                  />
                  <Line
                    type="monotone"
                    dataKey="forecast_demand"
                    name="Forecast"
                    stroke="#2563EB"
                    strokeDasharray="4 4"
                    strokeWidth={2}
                  />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                No demand history or forecasts generated yet.
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Charts Row 2 */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Delivery Status Breakdown</h2>
          <div className="h-56">
            {deliveryQuery.data?.delivery_status_breakdown.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={deliveryQuery.data.delivery_status_breakdown}
                    dataKey="count"
                    nameKey="status"
                    innerRadius={45}
                    outerRadius={75}
                  >
                    {deliveryQuery.data.delivery_status_breakdown.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                No shipments recorded yet.
              </div>
            )}
          </div>
        </Card>

        <Card className="space-y-3 lg:col-span-2">
          <h2 className="text-base font-semibold">Warehouse Stock Comparison</h2>
          <div className="h-56">
            {deliveryQuery.data?.warehouse_comparison.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={deliveryQuery.data.warehouse_comparison}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="warehouse_name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="units_on_hand" name="On Hand" fill="#0D9488" />
                  <Bar dataKey="units_reserved" name="Reserved" fill="#F59E0B" />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                No warehouses configured yet.
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Tables Row */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">Recent Orders</h2>
            <Link to="/app/orders" className="text-xs font-medium text-brand-teal hover:underline">
              View all →
            </Link>
          </div>
          {riskQuery.data?.recent_orders.length ? (
            <div className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
              {riskQuery.data.recent_orders.map((o) => (
                <div key={o.id} className="flex items-center justify-between py-2">
                  <div>
                    <Link to={`/app/orders/${o.id}`} className="font-medium hover:underline">
                      {o.order_number}
                    </Link>
                    <p className="text-xs text-slate-500">{o.order_date.slice(0, 10)}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-medium">${o.total_amount.toLocaleString()}</span>
                    <StatusBadge status={o.status} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-400">No orders yet.</p>
          )}
        </Card>

        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Calculated Replenishment Actions</h2>
          {recsQuery.data?.length ? (
            <div className="space-y-2.5 text-sm">
              {recsQuery.data.map((r, i) => (
                <div
                  key={i}
                  className="rounded-md border border-slate-200 p-3 dark:border-slate-800"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{r.title}</span>
                    <StatusBadge status={r.priority} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{r.evidence}</p>
                  <p className="mt-1 text-xs font-medium text-brand-teal">{r.suggested_action}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-400">
              No immediate reorder recommendations triggered.
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}
