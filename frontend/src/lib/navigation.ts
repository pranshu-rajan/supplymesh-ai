import {
  Activity,
  AlertTriangle,
  BarChart3,
  Boxes,
  Building2,
  ClipboardList,
  Compass,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  Lightbulb,
  Package,
  Route as RouteIcon,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Truck,
  User,
  Users,
  Warehouse,
} from "lucide-react";
import type { UserRole } from "@/types/auth";

export interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  adminOnly?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/app/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/app/products", label: "Products", icon: Package },
  { to: "/app/warehouses", label: "Warehouses", icon: Warehouse },
  { to: "/app/inventory", label: "Inventory", icon: Boxes },
  { to: "/app/orders", label: "Orders", icon: ShoppingCart },
  { to: "/app/suppliers", label: "Suppliers", icon: Users },
  { to: "/app/purchase-orders", label: "Purchase Orders", icon: ClipboardList },
  { to: "/app/shipments", label: "Shipments", icon: Truck },
  { to: "/app/forecasting", label: "Demand Forecast", icon: BarChart3 },
  { to: "/app/delay-prediction", label: "Delay Predictor", icon: Activity },
  { to: "/app/route-optimizer", label: "Route Optimizer", icon: RouteIcon },
  { to: "/app/warehouse-allocation", label: "Allocation", icon: Compass },
  { to: "/app/risk-center", label: "Risk Center", icon: AlertTriangle },
  { to: "/app/recommendations", label: "Recommendations", icon: Lightbulb },
  { to: "/app/simulator", label: "What-If Simulator", icon: FlaskConical },
  { to: "/app/reports", label: "Reports", icon: FileBarChart },
  { to: "/app/model-insights", label: "Model Insights", icon: ShieldCheck },
  { to: "/app/audit-logs", label: "Audit Logs", icon: Building2, adminOnly: true },
  { to: "/app/settings", label: "Settings", icon: Settings, adminOnly: true },
  { to: "/app/profile", label: "Profile", icon: User },
];

export function canAccessNavItem(item: NavItem, role: UserRole | null): boolean {
  if (!item.adminOnly) return true;
  return role === "administrator";
}
