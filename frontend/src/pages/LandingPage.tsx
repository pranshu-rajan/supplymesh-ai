import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BarChart3, CheckCircle2, Route as RouteIcon, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { fetchBackendHealth } from "@/lib/api";

export function LandingPage() {
  const {
    data: health,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["backend-health"],
    queryFn: fetchBackendHealth,
    retry: 1,
  });

  return (
    <div className="min-h-screen bg-brand-light text-slate-900 dark:bg-brand-dark dark:text-slate-100">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2 font-semibold text-brand-navy dark:text-white">
            <span className="inline-block h-3 w-3 rounded-full bg-brand-teal" />
            <span>SupplyMesh AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login">
              <Button variant="ghost">Log in</Button>
            </Link>
            <Link to="/app/dashboard">
              <Button variant="primary">
                Open Workspace <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-16">
        <section className="max-w-3xl space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
            <CheckCircle2 className="h-3.5 w-3.5 text-brand-teal" />
            <span>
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
          <p className="text-lg text-slate-600 dark:text-slate-300">
            SupplyMesh AI unifies demand forecasting, pre-dispatch shipment delay prediction,
            vehicle route optimization, and non-destructive disruption simulation on a multi-tenant
            Neon PostgreSQL platform.
          </p>

          <div className="flex flex-wrap gap-3">
            <Link to="/register">
              <Button size="lg" variant="default">
                Create Organization
              </Button>
            </Link>
            <Link to="/app/dashboard">
              <Button size="lg" variant="outline">
                Explore Platform Skeleton
              </Button>
            </Link>
          </div>
        </section>

        <section className="mt-16 grid gap-6 md:grid-cols-3">
          <Card>
            <BarChart3 className="h-6 w-6 text-brand-teal" />
            <h2 className="mt-4 text-lg font-semibold">Demand & Delay ML</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Chronological forecasting (7/30/90-day) and pre-dispatch delay risk scoring with
              calibrated probabilities and SHAP explanations.
            </p>
          </Card>
          <Card>
            <RouteIcon className="h-6 w-6 text-brand-blue" />
            <h2 className="mt-4 text-lg font-semibold">Operations Research</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Dijkstra, A*, OR-Tools CVRP/VRPTW routing, and linear/MILP warehouse allocation
              constrained by real stock and vehicle capacity.
            </p>
          </Card>
          <Card>
            <ShieldAlert className="h-6 w-6 text-brand-warning" />
            <h2 className="mt-4 text-lg font-semibold">Risk Center & Simulator</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Idempotent operational alerts, manager-approved replenishment recommendations, and a
              10-scenario What-If disruption simulator.
            </p>
          </Card>
        </section>
      </main>
    </div>
  );
}
