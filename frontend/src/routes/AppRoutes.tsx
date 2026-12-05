import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppLayout } from "@/layouts/AppLayout";
import { LandingPage } from "@/pages/LandingPage";
import { ForgotPasswordPage } from "@/pages/auth/ForgotPasswordPage";
import { LoginPage } from "@/pages/auth/LoginPage";
import { OnboardingPage } from "@/pages/auth/OnboardingPage";
import { RegisterPage } from "@/pages/auth/RegisterPage";
import { ResetPasswordPage } from "@/pages/auth/ResetPasswordPage";

const DashboardPage = lazy(() =>
  import("@/pages/app/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const ProductsPage = lazy(() =>
  import("@/pages/app/ProductsPage").then((m) => ({ default: m.ProductsPage }))
);
const WarehousesPage = lazy(() =>
  import("@/pages/app/WarehousesPage").then((m) => ({ default: m.WarehousesPage }))
);
const InventoryPage = lazy(() =>
  import("@/pages/app/InventoryPage").then((m) => ({ default: m.InventoryPage }))
);
const OrdersPage = lazy(() =>
  import("@/pages/app/OrdersPage").then((m) => ({ default: m.OrdersPage }))
);
const OrderDetailPage = lazy(() =>
  import("@/pages/app/OrderDetailPage").then((m) => ({ default: m.OrderDetailPage }))
);
const SuppliersPage = lazy(() =>
  import("@/pages/app/SuppliersPage").then((m) => ({ default: m.SuppliersPage }))
);
const SupplierDetailPage = lazy(() =>
  import("@/pages/app/SupplierDetailPage").then((m) => ({ default: m.SupplierDetailPage }))
);
const PurchaseOrdersPage = lazy(() =>
  import("@/pages/app/PurchaseOrdersPage").then((m) => ({ default: m.PurchaseOrdersPage }))
);
const ShipmentsPage = lazy(() =>
  import("@/pages/app/ShipmentsPage").then((m) => ({ default: m.ShipmentsPage }))
);
const ShipmentDetailPage = lazy(() =>
  import("@/pages/app/ShipmentDetailPage").then((m) => ({ default: m.ShipmentDetailPage }))
);
const ForecastingPage = lazy(() =>
  import("@/pages/app/ForecastingPage").then((m) => ({ default: m.ForecastingPage }))
);
const DelayPredictionPage = lazy(() =>
  import("@/pages/app/DelayPredictionPage").then((m) => ({ default: m.DelayPredictionPage }))
);
const RouteOptimizerPage = lazy(() =>
  import("@/pages/app/RouteOptimizerPage").then((m) => ({ default: m.RouteOptimizerPage }))
);
const WarehouseAllocationPage = lazy(() =>
  import("@/pages/app/WarehouseAllocationPage").then((m) => ({
    default: m.WarehouseAllocationPage,
  }))
);
const RiskCenterPage = lazy(() =>
  import("@/pages/app/RiskCenterPage").then((m) => ({ default: m.RiskCenterPage }))
);
const RecommendationsPage = lazy(() =>
  import("@/pages/app/RecommendationsPage").then((m) => ({ default: m.RecommendationsPage }))
);
const SimulatorPage = lazy(() =>
  import("@/pages/app/SimulatorPage").then((m) => ({ default: m.SimulatorPage }))
);
const ReportsPage = lazy(() =>
  import("@/pages/app/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const ModelInsightsPage = lazy(() =>
  import("@/pages/app/ModelInsightsPage").then((m) => ({ default: m.ModelInsightsPage }))
);
const AuditLogsPage = lazy(() =>
  import("@/pages/app/AuditLogsPage").then((m) => ({ default: m.AuditLogsPage }))
);
const SettingsPage = lazy(() =>
  import("@/pages/app/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);
const ProfilePage = lazy(() =>
  import("@/pages/app/ProfilePage").then((m) => ({ default: m.ProfilePage }))
);

function RouteFallback() {
  return <div className="p-6 text-sm text-slate-500">Loading module...</div>;
}

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />

        <Route element={<ProtectedRoute requireOrganization={false} />}>
          <Route path="/onboarding" element={<OnboardingPage />} />
        </Route>

        <Route element={<ProtectedRoute requireOrganization={true} />}>
          <Route path="/app" element={<AppLayout />}>
            <Route index element={<Navigate to="/app/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="products" element={<ProductsPage />} />
            <Route path="warehouses" element={<WarehousesPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="orders" element={<OrdersPage />} />
            <Route path="orders/:id" element={<OrderDetailPage />} />
            <Route path="suppliers" element={<SuppliersPage />} />
            <Route path="suppliers/:id" element={<SupplierDetailPage />} />
            <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
            <Route path="shipments" element={<ShipmentsPage />} />
            <Route path="shipments/:id" element={<ShipmentDetailPage />} />
            <Route path="forecasting" element={<ForecastingPage />} />
            <Route path="delay-prediction" element={<DelayPredictionPage />} />
            <Route path="route-optimizer" element={<RouteOptimizerPage />} />
            <Route path="warehouse-allocation" element={<WarehouseAllocationPage />} />
            <Route path="risk-center" element={<RiskCenterPage />} />
            <Route path="recommendations" element={<RecommendationsPage />} />
            <Route path="simulator" element={<SimulatorPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="model-insights" element={<ModelInsightsPage />} />
            <Route path="audit-logs" element={<AuditLogsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="profile" element={<ProfilePage />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
