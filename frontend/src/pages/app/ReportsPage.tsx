import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Printer } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { intelligenceService } from "@/services/intelligenceService";
import { downloadCsvFile } from "@/utils/download";

const REPORT_TYPES = [
  { value: "sales", label: "Sales Orders Report" },
  { value: "inventory", label: "Inventory Position Report" },
  { value: "demand_forecasts", label: "Demand Forecasts Report" },
  { value: "supplier_performance", label: "Supplier Performance Report" },
  { value: "warehouse_utilization", label: "Warehouse Utilization Report" },
  { value: "shipment_performance", label: "Shipment Performance Report" },
  { value: "delivery_risk", label: "Delivery Delay Risk Report" },
  { value: "route_optimization", label: "Route Optimization Report" },
  { value: "scenario_comparison", label: "What-If Scenario Comparison" },
  { value: "model_evaluation", label: "ML Model Evaluation Report" },
];

export function ReportsPage() {
  const [reportType, setReportType] = useState("inventory");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const reportQuery = useQuery({
    queryKey: ["report", reportType, startDate, endDate],
    queryFn: () =>
      intelligenceService.fetchReportJson(reportType, {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      }),
  });

  const handleExportCsv = async () => {
    const csv = await intelligenceService.exportReportCsv(reportType, {
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    });
    downloadCsvFile(`supplymesh-${reportType}-report.csv`, csv);
  };

  const rows = reportQuery.data?.rows ?? [];
  const columns = rows.length > 0 ? Object.keys(rows[0]) : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Reports &amp; Exports</h1>
          <p className="text-sm text-slate-500">
            Formula-safe CSV exports and printable operational, ML, and simulation reports.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => window.print()}>
            <Printer className="h-4 w-4" /> Print / PDF
          </Button>
          <Button variant="primary" size="sm" onClick={() => void handleExportCsv()}>
            <Download className="h-4 w-4" /> Export CSV
          </Button>
        </div>
      </div>

      <Card className="grid gap-4 sm:grid-cols-3">
        <div className="space-y-1">
          <Label>Report Type</Label>
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            {REPORT_TYPES.map((rt) => (
              <option key={rt.value} value={rt.value}>
                {rt.label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label>Start Date (optional)</Label>
          <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label>End Date (optional)</Label>
          <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        </div>
      </Card>

      <Card className="space-y-3">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>
            Source classification:{" "}
            <strong className="uppercase">{reportQuery.data?.data_label}</strong>
          </span>
          <span>{reportQuery.data?.row_count ?? 0} row(s)</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-800">
              <tr>
                {columns.map((c) => (
                  <th key={c} className="py-2 pr-4">
                    {c.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {rows.slice(0, 100).map((row, rIdx) => (
                <tr key={rIdx}>
                  {columns.map((c) => (
                    <td key={c} className="py-2 pr-4">
                      {String(row[c] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td className="py-6 text-center text-slate-400">
                    No records found for this report.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
