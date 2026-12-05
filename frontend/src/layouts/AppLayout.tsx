import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bell, Bot, Command, LogOut, Menu, Moon, Search, Sun, X } from "lucide-react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ColdStartBanner } from "@/components/shared/ColdStartBanner";
import { CommandPalette } from "@/components/shared/CommandPalette";
import { CopilotDrawer } from "@/components/shared/CopilotDrawer";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/useAuth";
import { canAccessNavItem, NAV_ITEMS } from "@/lib/navigation";
import { cn } from "@/lib/utils";
import { intelligenceService } from "@/services/intelligenceService";
import { operationsService } from "@/services/operationsService";

export function AppLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [globalQuery, setGlobalQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);

  const location = useLocation();
  const navigate = useNavigate();
  const { user, activeMembership, activeRole, switchOrganization, logout } = useAuth();

  const visibleNavItems = useMemo(
    () => NAV_ITEMS.filter((item) => canAccessNavItem(item, activeRole)),
    [activeRole]
  );

  const riskSummaryQuery = useQuery({
    queryKey: ["nav-risk-summary", activeMembership?.organization_id],
    queryFn: intelligenceService.getRiskSummary,
    enabled: Boolean(activeMembership),
  });

  const openAlertsQuery = useQuery({
    queryKey: ["nav-open-alerts", activeMembership?.organization_id],
    queryFn: () => intelligenceService.listRisks({ status: "open", page: 1, page_size: 5 }),
    enabled: Boolean(activeMembership) && alertsOpen,
  });

  const trimmedSearch = globalQuery.trim();
  const searchResultsQuery = useQuery({
    queryKey: ["global-search", activeMembership?.organization_id, trimmedSearch],
    queryFn: async () => {
      const [prods, ords, sups] = await Promise.all([
        operationsService.listProducts({ search: trimmedSearch, page: 1, page_size: 3 }),
        operationsService.listOrders({ search: trimmedSearch, page: 1, page_size: 3 }),
        operationsService.listSuppliers({ search: trimmedSearch, page: 1, page_size: 3 }),
      ]);
      return {
        products: prods.items,
        orders: ords.items,
        suppliers: sups.items,
      };
    },
    enabled: Boolean(activeMembership) && trimmedSearch.length >= 2,
  });

  const openAlertCount = Object.values(riskSummaryQuery.data?.open_by_severity ?? {}).reduce(
    (sum, n) => sum + n,
    0
  );

  const currentBreadcrumb = useMemo(() => {
    const matched = NAV_ITEMS.find((item) => location.pathname.startsWith(item.to));
    return matched?.label ?? "Workspace";
  }, [location.pathname]);

  const toggleTheme = () => {
    const next = !darkMode;
    setDarkMode(next);
    document.documentElement.classList.toggle("dark", next);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const renderNavLinks = (collapsed: boolean, onNavigate?: () => void) => (
    <nav className="flex-1 space-y-1 overflow-y-auto p-2" aria-label="Main navigation">
      {visibleNavItems.map((item) => {
        const Icon = item.icon;
        const active = location.pathname.startsWith(item.to);
        return (
          <Link
            key={item.to}
            to={item.to}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
              active
                ? "bg-brand-teal/10 text-brand-teal"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            )}
            title={collapsed ? item.label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">{item.label}</span>}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-brand-light text-slate-900 dark:bg-brand-dark dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden flex-col border-r border-slate-200 bg-white transition-all duration-200 dark:border-slate-800 dark:bg-slate-900 lg:flex",
          sidebarCollapsed ? "w-16" : "w-64"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-3 dark:border-slate-800">
          {!sidebarCollapsed && (
            <Link
              to="/"
              className="flex items-center gap-2 font-semibold text-brand-navy dark:text-white"
            >
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-brand-teal" />
              <span>SupplyMesh AI</span>
            </Link>
          )}
          <Button
            variant="ghost"
            size="sm"
            aria-label="Toggle sidebar"
            onClick={() => setSidebarCollapsed((prev) => !prev)}
          >
            <Menu className="h-4 w-4" />
          </Button>
        </div>
        {renderNavLinks(sidebarCollapsed)}
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            aria-hidden="true"
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Mobile navigation"
            className="relative z-50 flex w-64 flex-col bg-white dark:bg-slate-900"
          >
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-3 dark:border-slate-800">
              <span className="font-semibold text-brand-navy dark:text-white">SupplyMesh AI</span>
              <Button
                variant="ghost"
                size="sm"
                aria-label="Close mobile navigation"
                onClick={() => setMobileMenuOpen(false)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            {renderNavLinks(false, () => setMobileMenuOpen(false))}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 dark:border-slate-800 dark:bg-slate-900 sm:px-6">
          <div className="flex items-center gap-2 text-sm">
            <Button
              variant="ghost"
              size="sm"
              className="lg:hidden"
              aria-label="Open navigation menu"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-4 w-4" />
            </Button>

            {user && user.memberships.length > 0 && (
              <select
                aria-label="Active organization"
                value={activeMembership?.organization_id ?? ""}
                onChange={(e) => switchOrganization(e.target.value)}
                className="h-8 max-w-[160px] truncate rounded-md border border-slate-300 bg-white px-2 text-xs font-medium dark:border-slate-700 dark:bg-slate-950 sm:max-w-xs"
              >
                {user.memberships
                  .filter((m) => m.status === "active")
                  .map((m) => (
                    <option key={m.organization_id} value={m.organization_id}>
                      {m.organization_name}
                    </option>
                  ))}
              </select>
            )}

            <span className="hidden text-xs text-slate-400 md:inline">/ {currentBreadcrumb}</span>
          </div>

          {/* Global Search */}
          <div className="relative hidden max-w-xs flex-1 md:block">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
              <Input
                aria-label="Global search"
                placeholder="Search SKU, order #, supplier..."
                value={globalQuery}
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setTimeout(() => setSearchFocused(false), 200)}
                onChange={(e) => setGlobalQuery(e.target.value)}
                className="h-8 pl-8 text-xs"
              />
            </div>
            {searchFocused && trimmedSearch.length >= 2 && searchResultsQuery.data && (
              <div className="absolute left-0 right-0 top-9 z-30 rounded-md border border-slate-200 bg-white p-2 text-xs shadow-lg dark:border-slate-700 dark:bg-slate-900">
                {searchResultsQuery.data.products.map((p) => (
                  <Link
                    key={p.id}
                    to="/app/products"
                    className="block rounded px-2 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <span className="font-mono text-brand-teal">{p.sku}</span> — {p.name}
                  </Link>
                ))}
                {searchResultsQuery.data.orders.map((o) => (
                  <Link
                    key={o.id}
                    to={`/app/orders/${o.id}`}
                    className="block rounded px-2 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    Order {o.order_number} ({o.status})
                  </Link>
                ))}
                {searchResultsQuery.data.suppliers.map((s) => (
                  <Link
                    key={s.id}
                    to={`/app/suppliers/${s.id}`}
                    className="block rounded px-2 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    Supplier: {s.name}
                  </Link>
                ))}
                {searchResultsQuery.data.products.length === 0 &&
                  searchResultsQuery.data.orders.length === 0 &&
                  searchResultsQuery.data.suppliers.length === 0 && (
                    <p className="px-2 py-1 text-slate-400">No matches found.</p>
                  )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              aria-label="Open command palette"
              onClick={() => setCommandOpen(true)}
              className="hidden gap-1.5 text-xs sm:inline-flex"
            >
              <Command className="h-3.5 w-3.5" />
              <span className="font-mono text-[10px] text-slate-400">Ctrl K</span>
            </Button>

            <Button
              variant="primary"
              size="sm"
              aria-label="Open SupplyMesh Copilot"
              onClick={() => setCopilotOpen(true)}
              className="gap-1.5 text-xs"
            >
              <Bot className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Copilot</span>
            </Button>

            {/* Notification Panel */}
            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                aria-label="Open risk notifications"
                aria-expanded={alertsOpen}
                aria-haspopup="true"
                onClick={() => setAlertsOpen((p) => !p)}
              >
                <Bell className="h-4 w-4" />
                {openAlertCount > 0 && (
                  <span className="ml-1 rounded-full bg-brand-danger px-1.5 text-[10px] font-semibold text-white">
                    {openAlertCount}
                  </span>
                )}
              </Button>
              {alertsOpen && (
                <div className="absolute right-0 top-10 z-30 w-80 rounded-md border border-slate-200 bg-white p-3 text-xs shadow-lg dark:border-slate-700 dark:bg-slate-900">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-semibold">Open Risk Alerts</span>
                    <Link
                      to="/app/risk-center"
                      onClick={() => setAlertsOpen(false)}
                      className="text-brand-teal hover:underline"
                    >
                      View Risk Center
                    </Link>
                  </div>
                  <div className="divide-y divide-slate-200 dark:divide-slate-800">
                    {openAlertsQuery.data?.items.map((al) => (
                      <div key={al.id} className="space-y-1 py-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-medium">{al.title}</span>
                          <StatusBadge status={al.severity} />
                        </div>
                        <p className="truncate text-slate-500">{al.description}</p>
                      </div>
                    ))}
                    {openAlertsQuery.data?.items.length === 0 && (
                      <p className="py-3 text-center text-slate-400">No open alerts.</p>
                    )}
                  </div>
                </div>
              )}
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
            {user && (
              <Link
                to="/app/profile"
                className="hidden text-xs font-medium text-slate-600 hover:underline dark:text-slate-300 md:inline"
              >
                {user.full_name}
              </Link>
            )}
            <Button variant="outline" size="sm" onClick={handleLogout} aria-label="Sign out">
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </header>

        <ColdStartBanner />

        {activeRole === "demo_viewer" && (
          <div className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-xs font-medium text-amber-900 dark:border-amber-900/40 dark:bg-amber-950/40 dark:text-amber-200">
            Demo Viewer Mode: You are viewing an isolated demonstration organization with read-only
            access.
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>

      <CommandPalette
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        onOpenCopilot={() => setCopilotOpen(true)}
        darkMode={darkMode}
        onToggleTheme={toggleTheme}
      />
      <CopilotDrawer open={copilotOpen} onClose={() => setCopilotOpen(false)} />
    </div>
  );
}
