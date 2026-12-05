import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  CheckCircle2,
  Database,
  Globe,
  Route as RouteIcon,
  ShieldAlert,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { fetchBackendHealth } from "@/lib/api";

type PreviewTab = "ml" | "optimization" | "intel";

export function LandingPage() {
  const [tab, setTab] = useState<PreviewTab>("ml");
  const [demoLoading, setDemoLoading] = useState(false);
  const { loginDemo } = useAuth();
  const navigate = useNavigate();

  const {
    data: health,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["backend-health"],
    queryFn: fetchBackendHealth,
    retry: 1,
  });

  const handleLaunchDemo = async () => {
    setDemoLoading(true);
    try {
      await loginDemo();
      navigate("/app/dashboard", { replace: true });
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-brand-dark dark:text-slate-100">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5 font-semibold tracking-tight text-brand-navy dark:text-white">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-brand-teal" />
            <span>SupplyMesh AI</span>
            <span className="hidden rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-500 dark:border-slate-700 sm:inline">
              CONTROL TOWER
            </span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login">
              <Button variant="ghost" size="sm">
                Log in
              </Button>
            </Link>
            <Link to="/app/dashboard">
              <Button variant="primary" size="sm">
                Open Workspace <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-14">
        <div className="grid gap-10 lg:grid-cols-12 lg:items-start">
          <section className="space-y-6 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
              <CheckCircle2 className="h-3.5 w-3.5 text-brand-teal" />
              <span className="font-mono">
                API Status:{" "}
                {isLoading
                  ? "Checking..."
                  : isError
                    ? "Offline (start FastAPI on :8000)"
                    : `${health?.status.toUpperCase()} (${health?.environment})`}
              </span>
            </div>

            <h1 className="text-4xl font-bold tracking-tight text-brand-navy dark:text-white sm:text-5xl">
              Predict disruptions. Optimize operations. Deliver smarter.
            </h1>

            <p className="max-w-2xl text-base leading-relaxed text-slate-600 dark:text-slate-300">
              Multi-tenant supply chain control tower combining DataCo-trained demand &amp; delay ML
              models, Google OR-Tools &amp; SciPy HiGHS optimization, live Open-Meteo/GDELT/OSRM
              external feeds, and transactional Neon PostgreSQL + PostGIS inventory enforcement.
            </p>

            <div className="flex flex-wrap gap-3">
              <Button size="lg" variant="primary" disabled={demoLoading} onClick={handleLaunchDemo}>
                {demoLoading ? "Starting Demo..." : "Try Live Read-Only Demo"}{" "}
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Link to="/register">
                <Button size="lg" variant="outline">
                  Create Organization
                </Button>
              </Link>
            </div>

            <div className="grid grid-cols-3 gap-4 border-t border-slate-200 pt-6 dark:border-slate-800">
              <div>
                <p className="font-mono text-lg font-bold tabular-nums text-brand-navy dark:text-white">
                  180,519
                </p>
                <p className="text-xs text-slate-500">DataCo records audited</p>
              </div>
              <div>
                <p className="font-mono text-lg font-bold tabular-nums text-brand-navy dark:text-white">
                  6 Roles
                </p>
                <p className="text-xs text-slate-500">Backend-enforced RBAC</p>
              </div>
              <div>
                <p className="font-mono text-lg font-bold tabular-nums text-brand-navy dark:text-white">
                  10 Scenarios
                </p>
                <p className="text-xs text-slate-500">Non-destructive simulator</p>
              </div>
            </div>
          </section>

          {/* Interactive Architecture & Benchmark Preview */}
          <Card className="space-y-4 lg:col-span-5">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
              <span className="font-mono text-xs font-semibold uppercase tracking-wider text-slate-500">
                Engine Inspector
              </span>
              <div className="flex gap-1">
                {(
                  [
                    { id: "ml", label: "ML" },
                    { id: "optimization", label: "OR / VRP" },
                    { id: "intel", label: "RAG & Live" },
                  ] as const
                ).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setTab(item.id)}
                    className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                      tab === item.id
                        ? "bg-brand-navy text-white dark:bg-brand-teal"
                        : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            {tab === "ml" && (
              <div className="space-y-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-brand-navy dark:text-white">
                  <BarChart3 className="h-4 w-4 text-brand-teal" />
                  Offline-Trained DataCo Pipelines (Zero Leakage)
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="rounded border border-slate-200 p-2.5 dark:border-slate-800">
                    <p className="text-slate-500">Demand Forecaster</p>
                    <p className="mt-1 font-mono text-sm font-semibold tabular-nums">
                      Test WAPE 0.2232
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Linear Regression · R² 0.7610
                    </p>
                  </div>
                  <div className="rounded border border-slate-200 p-2.5 dark:border-slate-800">
                    <p className="text-slate-500">Delay Classifier</p>
                    <p className="mt-1 font-mono text-sm font-semibold tabular-nums">
                      ROC-AUC 0.7484
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Gradient Boosting · Brier 0.1884
                    </p>
                  </div>
                </div>
                <p className="text-slate-500">
                  Chronological splits exclude post-dispatch columns and provide 95% intervals +
                  per-factor risk explanations.
                </p>
              </div>
            )}

            {tab === "optimization" && (
              <div className="space-y-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-brand-navy dark:text-white">
                  <RouteIcon className="h-4 w-4 text-brand-blue" />
                  Operations Research &amp; PostGIS Spatial Engine
                </div>
                <div className="space-y-2">
                  <div className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <span>Shortest Path</span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      Dijkstra &amp; A* (Haversine)
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <span>Vehicle Routing</span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      OR-Tools CVRP / VRPTW + OSRM
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <span>Warehouse Allocation</span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      SciPy HiGHS MILP vs Greedy
                    </span>
                  </div>
                </div>
              </div>
            )}

            {tab === "intel" && (
              <div className="space-y-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-brand-navy dark:text-white">
                  <Bot className="h-4 w-4 text-brand-teal" />
                  Grounded Hybrid RAG &amp; Free Public Feeds
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 dark:border-slate-800">
                    <Database className="h-3.5 w-3.5 text-brand-teal" />
                    <span>Tenant SQL + TF-IDF</span>
                  </div>
                  <div className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 dark:border-slate-800">
                    <Activity className="h-3.5 w-3.5 text-brand-blue" />
                    <span>Open-Meteo Weather</span>
                  </div>
                  <div className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 dark:border-slate-800">
                    <Globe className="h-3.5 w-3.5 text-brand-warning" />
                    <span>GDELT / Tavily Intel</span>
                  </div>
                  <div className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 dark:border-slate-800">
                    <ShieldAlert className="h-3.5 w-3.5 text-brand-danger" />
                    <span>Groq LLM Synthesis</span>
                  </div>
                </div>
                <p className="text-slate-500">
                  Every Copilot citation links back to verified Neon tenant records, internal docs,
                  or live external advisories.
                </p>
              </div>
            )}
          </Card>
        </div>
      </main>
    </div>
  );
}
