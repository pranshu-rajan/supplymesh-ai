import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import { ColdStartBanner } from "@/components/shared/ColdStartBanner";
import { AuthContext, type AuthContextValue } from "@/hooks/useAuth";
import { AppLayout } from "@/layouts/AppLayout";
import { coldStartEvents, tokenStorage } from "@/lib/api";
import { canAccessNavItem, NAV_ITEMS } from "@/lib/navigation";
import { DashboardPage } from "@/pages/app/DashboardPage";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchBackendHealth: vi.fn().mockResolvedValue({
      status: "ok",
      service: "SupplyMesh AI",
      environment: "test",
    }),
  };
});

vi.mock("@/services/operationsService", () => ({
  operationsService: {
    listWarehouses: vi.fn().mockResolvedValue([]),
    getDashboardSummary: vi.fn().mockResolvedValue({
      total_orders: 12,
      total_revenue: 4800,
      gross_profit: 1900,
      active_shipments: 3,
      on_time_delivery_rate: null,
      delayed_delivery_rate: null,
      at_risk_shipments: 1,
      total_inventory_value: 15200,
      products_below_reorder_level: 2,
      projected_stockouts: 1,
      avg_supplier_lead_time: 6.5,
      avg_shipping_cost: 18.2,
      inventory_turnover: null,
      kpi_formulas: {
        total_orders: "COUNT(orders)",
        total_revenue: "SUM(line_total)",
        gross_profit: "SUM(line_total - cost)",
      },
      data_notes: ["No completed deliveries with actual/estimated dates yet."],
    }),
    getDashboardTrends: vi.fn().mockResolvedValue({ revenue_series: [], demand_series: [] }),
    getDeliveryPerformance: vi.fn().mockResolvedValue({
      delivery_status_breakdown: [],
      warehouse_comparison: [],
      supplier_rankings: [],
    }),
    getInventoryRisk: vi.fn().mockResolvedValue({
      risk_distribution: [],
      top_selling_products: [],
      recent_orders: [],
      recent_alerts: [],
    }),
    getDashboardRecommendations: vi.fn().mockResolvedValue([]),
    listProducts: vi.fn().mockResolvedValue({
      items: [{ id: "p-1", sku: "SKU-101", name: "Thermal Scanner" }],
      total: 1,
      page: 1,
      page_size: 3,
      total_pages: 1,
    }),
    listOrders: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 3, total_pages: 1 }),
    listSuppliers: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 3, total_pages: 1 }),
  },
}));

vi.mock("@/services/intelService", () => ({
  intelService: {
    getCapabilities: vi.fn().mockResolvedValue({
      groq_configured: true,
      groq_model: "llama-3.3-70b-versatile",
      tavily_configured: false,
      openrouteservice_configured: false,
      zero_key_apis: ["open-meteo", "gdelt_doc_2.0", "frankfurter_ecb", "osrm_photon"],
    }),
    getFxRates: vi.fn().mockResolvedValue({
      status: "live",
      source: "frankfurter_ecb",
      base: "USD",
      date: "2026-12-05",
      rates: { USD: 1, EUR: 0.92, INR: 84.5 },
    }),
    askCopilot: vi.fn().mockResolvedValue({
      answer: "SKU-101 requires replenishment based on verified inventory thresholds.",
      provider: "groq",
      model: "llama-3.3-70b-versatile",
      grounded_sources: ["tenant_sql_db", "docs_tfidf"],
      citations: [{ label: "Low-Stock Inventory", source_type: "database", route: "/app/inventory" }],
      warning: null,
    }),
  },
}));

vi.mock("@/services/intelligenceService", () => ({
  intelligenceService: {
    getRiskSummary: vi.fn().mockResolvedValue({
      open_by_severity: { critical: 2, high: 3 },
      by_status: { open: 5 },
    }),
    listRisks: vi.fn().mockResolvedValue({
      items: [
        {
          id: "risk-1",
          alert_type: "stockout",
          severity: "critical",
          entity_type: "product",
          entity_id: "p-1",
          title: "Critical Low Stock on SKU-101",
          description: "Available inventory fell below safety stock threshold.",
          evidence: {},
          recommendation: "Create purchase order",
          status: "open",
          assigned_user_id: null,
          created_at: "2026-12-01T00:00:00Z",
          resolved_at: null,
        },
      ],
      total: 1,
      page: 1,
      page_size: 5,
      total_pages: 1,
    }),
  },
}));

describe("SupplyMesh AI Auth, Routing & Phase 3 Dashboard", () => {
  beforeEach(() => {
    tokenStorage.clear();
  });

  it("renders the landing page headline and API status", async () => {
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(
      screen.getByRole("heading", {
        name: /Predict disruptions\. Optimize operations\. Deliver smarter\./i,
      })
    ).toBeInTheDocument();
    expect(await screen.findByText(/API Status:/i)).toBeInTheDocument();
  });

  it("redirects unauthenticated visitors from /app/dashboard to /login", async () => {
    window.history.pushState({}, "", "/app/dashboard");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /Sign in/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Try Read-Only Demo Viewer/i })).toBeInTheDocument();
  });

  it("validates login form fields before submission", async () => {
    window.history.pushState({}, "", "/login");
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));
    expect(await screen.findByText(/Enter a valid email address\./i)).toBeInTheDocument();
    expect(await screen.findByText(/Password is required\./i)).toBeInTheDocument();
  });

  it("renders real dashboard KPIs and shows N/A for missing delivery metrics", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const mockAuth: AuthContextValue = {
      user: null,
      activeMembership: {
        membership_id: "m-1",
        organization_id: "org-1",
        organization_name: "Test Org",
        organization_slug: "test-org",
        is_demo: false,
        role: "administrator",
        status: "active",
      },
      activeRole: "administrator",
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      loginDemo: vi.fn(),
      logout: vi.fn(),
      refreshMe: vi.fn(),
      switchOrganization: vi.fn(),
    };
    render(
      <QueryClientProvider client={qc}>
        <AuthContext.Provider value={mockAuth}>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>
    );
    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getByText("$4,800")).toBeInTheDocument();
    expect(screen.getByText("N/A")).toBeInTheDocument();
    expect(
      screen.getByText(/No completed deliveries with actual\/estimated dates yet\./i)
    ).toBeInTheDocument();
  });

  it("filters admin-only navigation links by user role", () => {
    const adminVisible = NAV_ITEMS.filter((item) => canAccessNavItem(item, "administrator"));
    const analystVisible = NAV_ITEMS.filter((item) => canAccessNavItem(item, "data_analyst"));
    const demoVisible = NAV_ITEMS.filter((item) => canAccessNavItem(item, "demo_viewer"));

    expect(adminVisible.some((i) => i.to === "/app/audit-logs")).toBe(true);
    expect(adminVisible.some((i) => i.to === "/app/settings")).toBe(true);
    expect(analystVisible.some((i) => i.to === "/app/audit-logs")).toBe(false);
    expect(analystVisible.some((i) => i.to === "/app/settings")).toBe(false);
    expect(demoVisible.some((i) => i.to === "/app/dashboard")).toBe(true);
    expect(demoVisible.some((i) => i.to === "/app/settings")).toBe(false);
  });

  it("toggles ColdStartBanner visibility from coldStartEvents", () => {
    render(<ColdStartBanner />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      coldStartEvents.emit(true);
    });
    expect(screen.getByRole("status")).toHaveTextContent(/render cold starts/i);

    act(() => {
      coldStartEvents.emit(false);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("renders AppLayout with demo banner, risk badge, mobile drawer, and global search", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const mockAuth: AuthContextValue = {
      user: {
        id: "u-demo",
        email: "demo@supplymesh.ai",
        full_name: "Demo Viewer",
        avatar_url: null,
        is_verified: true,
        memberships: [
          {
            membership_id: "m-1",
            organization_id: "org-demo",
            organization_name: "SupplyMesh Demo Corp",
            organization_slug: "demo-org",
            is_demo: true,
            role: "demo_viewer",
            status: "active",
          },
        ],
      },
      activeMembership: {
        membership_id: "m-1",
        organization_id: "org-demo",
        organization_name: "SupplyMesh Demo Corp",
        organization_slug: "demo-org",
        is_demo: true,
        role: "demo_viewer",
        status: "active",
      },
      activeRole: "demo_viewer",
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      loginDemo: vi.fn(),
      logout: vi.fn(),
      refreshMe: vi.fn(),
      switchOrganization: vi.fn(),
    };

    render(
      <QueryClientProvider client={qc}>
        <AuthContext.Provider value={mockAuth}>
          <MemoryRouter initialEntries={["/app/dashboard"]}>
            <Routes>
              <Route path="/app" element={<AppLayout />}>
                <Route path="dashboard" element={<div>Inner Workspace Content</div>} />
              </Route>
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>
    );

    expect(screen.getByText(/Demo Viewer Mode/i)).toBeInTheDocument();
    expect(screen.getByText("Inner Workspace Content")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Settings$/i })).not.toBeInTheDocument();

    // Risk badge from mocked summary (2 + 3 = 5)
    expect(await screen.findByText("5")).toBeInTheDocument();

    // Open notifications panel
    fireEvent.click(screen.getByRole("button", { name: /Open risk notifications/i }));
    expect(await screen.findByText(/Critical Low Stock on SKU-101/i)).toBeInTheDocument();

    // Open mobile navigation drawer
    fireEvent.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    expect(screen.getByRole("dialog", { name: /Mobile navigation/i })).toBeInTheDocument();

    // Global search popover
    const searchInput = screen.getByRole("textbox", { name: /Global search/i });
    fireEvent.focus(searchInput);
    fireEvent.change(searchInput, { target: { value: "SKU" } });
    expect(await screen.findByText(/Thermal Scanner/i)).toBeInTheDocument();

    // Open Command Palette via button
    fireEvent.click(screen.getByRole("button", { name: /Open command palette/i }));
    expect(screen.getByRole("dialog", { name: /Command palette/i })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });

    // Open SupplyMesh Copilot drawer and ask a grounded question
    fireEvent.click(screen.getByRole("button", { name: /Open SupplyMesh Copilot/i }));
    const copilotDialog = screen.getByRole("dialog", { name: /SupplyMesh Grounded Copilot/i });
    expect(copilotDialog).toBeInTheDocument();

    const promptInput = screen.getByRole("textbox", { name: /Ask SupplyMesh Copilot/i });
    fireEvent.change(promptInput, { target: { value: "Which SKUs need replenishment?" } });
    fireEvent.submit(promptInput.closest("form")!);
    expect(
      await screen.findByText(/SKU-101 requires replenishment based on verified inventory thresholds\./i)
    ).toBeInTheDocument();
  });

  it("switches Engine Inspector tabs on LandingPage cleanly", () => {
    window.history.pushState({}, "", "/");
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /OR \/ VRP/i }));
    expect(screen.getByText(/Operations Research & PostGIS Spatial Engine/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /RAG & Live/i }));
    expect(screen.getByText(/Grounded Hybrid RAG & Free Public Feeds/i)).toBeInTheDocument();
  });
});
