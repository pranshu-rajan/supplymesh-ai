import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "@/components/ui/card";
import { mlService } from "@/services/mlService";

export function ModelInsightsPage() {
  const [selectedId, setSelectedId] = useState("model-2");

  const modelsQuery = useQuery({
    queryKey: ["ml-models"],
    queryFn: mlService.listModels,
  });

  const detailQuery = useQuery({
    queryKey: ["ml-model-detail", selectedId],
    queryFn: () => mlService.getModelMetrics(selectedId),
  });

  const meta = detailQuery.data as
    | {
        display_name?: string;
        model_type?: string;
        version?: string;
        dataset_source?: string;
        dataset_hash?: string;
        training_date?: string;
        train_samples?: number;
        validation_samples?: number;
        test_samples?: number;
        test_metrics?: Record<string, unknown>;
        model_comparison?: Array<{
          model_name: string;
          val_metrics?: Record<string, number>;
          test_metrics?: Record<string, number>;
        }>;
        feature_importance?: Array<{ feature: string; importance: number }>;
        roc_curve?: Array<{ x: number; y: number }>;
        actual_vs_predicted_sample?: Array<{ date: string; actual: number; predicted: number }>;
        limitations?: string[];
      }
    | undefined;

  const cm = meta?.test_metrics?.confusion_matrix as
    { tn: number; fp: number; fn: number; tp: number } | undefined;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">ML Model Insights</h1>
          <p className="text-sm text-slate-500">
            Genuine holdout evaluation metrics, model comparisons, feature importance, and
            limitations.
          </p>
        </div>
        <div className="flex gap-2">
          {modelsQuery.data?.map((m) => (
            <button
              key={m.id}
              onClick={() => setSelectedId(m.id)}
              className={`rounded-md border px-3 py-1.5 text-xs font-medium ${
                selectedId === m.id
                  ? "border-brand-teal bg-brand-teal text-white"
                  : "border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              }`}
            >
              {m.display_name}
            </button>
          ))}
        </div>
      </div>

      {meta && (
        <>
          <Card className="grid gap-4 text-sm sm:grid-cols-4">
            <div>
              <p className="text-xs text-slate-500">Selected Model</p>
              <p className="font-semibold">
                {meta.display_name} (v{meta.version})
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Dataset Source</p>
              <p className="font-medium">{meta.dataset_source}</p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Samples (Train / Val / Test)</p>
              <p className="font-medium">
                {meta.train_samples} / {meta.validation_samples} / {meta.test_samples}
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Dataset SHA-256</p>
              <p className="truncate font-mono text-xs">{meta.dataset_hash}</p>
            </div>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            {meta.feature_importance && meta.feature_importance.length > 0 && (
              <Card className="space-y-3">
                <h2 className="text-base font-semibold">Top Feature Importances / SHAP Drivers</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      layout="vertical"
                      data={meta.feature_importance.slice(0, 10)}
                      margin={{ left: 80 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis
                        type="category"
                        dataKey="feature"
                        tick={{ fontSize: 10 }}
                        width={140}
                      />
                      <Tooltip />
                      <Bar dataKey="importance" fill="#0D9488" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            )}

            {meta.roc_curve && meta.roc_curve.length > 0 && (
              <Card className="space-y-3">
                <h2 className="text-base font-semibold">Test ROC Curve &amp; Confusion Matrix</h2>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={meta.roc_curve}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="x" name="FPR" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="y" name="TPR" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="y"
                        stroke="#2563EB"
                        strokeWidth={2}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                {cm && (
                  <div className="grid grid-cols-2 gap-2 text-center text-xs">
                    <div className="rounded bg-emerald-50 p-2">TN: {cm.tn}</div>
                    <div className="rounded bg-amber-50 p-2">FP: {cm.fp}</div>
                    <div className="rounded bg-amber-50 p-2">FN: {cm.fn}</div>
                    <div className="rounded bg-emerald-50 p-2">TP: {cm.tp}</div>
                  </div>
                )}
              </Card>
            )}

            {meta.actual_vs_predicted_sample && meta.actual_vs_predicted_sample.length > 0 && (
              <Card className="space-y-3">
                <h2 className="text-base font-semibold">Test Set Actual vs Predicted</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={meta.actual_vs_predicted_sample}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="actual" stroke="#0F172A" dot={false} />
                      <Line type="monotone" dataKey="predicted" stroke="#0D9488" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            )}
          </div>

          {meta.model_comparison && (
            <Card className="space-y-3">
              <h2 className="text-base font-semibold">Offline Model Comparison Table (Test Set)</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-800">
                    <tr>
                      <th className="py-2 pr-4">Model</th>
                      {Object.keys(meta.model_comparison[0]?.test_metrics ?? {})
                        .filter((k) => k !== "confusion_matrix")
                        .map((metric) => (
                          <th key={metric} className="py-2 pr-4">
                            {metric}
                          </th>
                        ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {meta.model_comparison.map((row) => (
                      <tr key={row.model_name}>
                        <td className="py-2 pr-4 font-medium">{row.model_name}</td>
                        {Object.entries(row.test_metrics ?? {})
                          .filter(([k]) => k !== "confusion_matrix")
                          .map(([k, v]) => (
                            <td key={k} className="py-2 pr-4">
                              {String(v)}
                            </td>
                          ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {meta.limitations && (
            <Card className="space-y-2">
              <h2 className="text-base font-semibold">Known Model Limitations</h2>
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600 dark:text-slate-300">
                {meta.limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
