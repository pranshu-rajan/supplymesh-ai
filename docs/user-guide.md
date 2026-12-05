# SupplyMesh AI — User Guide

Welcome to **SupplyMesh AI** (*Predict disruptions. Optimize operations. Deliver smarter.*). This guide walks each role through onboarding, daily operations, predictive ML workflows, optimization tools, and governance exports.

---

## 1. Getting Started & Roles

### Quick Demo Mode (Read-Only)
1. Open the app (`/` or `/login`) and click **Try Read-Only Demo Viewer**.
2. You are signed into the isolated `demo-org` workspace seeded with real DataCo-derived supply chain history, forecasts, delay predictions, routes, risks, and recommendations.
3. All write actions (create, edit, approve, delete, settings) are disabled in Demo Viewer mode cleanly via RBAC both in the UI and backend API.

### Creating Your Own Organization
1. Visit `/register`, enter Full Name, Work Email, and Password.
2. Complete **Onboarding** (`/onboarding`) to provision your organization slug, base currency, and timezone. Your first account receives the `administrator` role for that organization.
3. Organization Admins can invite additional members under **Settings** (`/app/settings`) using any of the 5 operational roles (`administrator`, `supply_chain_manager`, `warehouse_manager`, `logistics_manager`, `data_analyst`).

---

## 2. Executive & Core Operations Modules

- **Executive Dashboard (`/app/dashboard`)**: Monitor KPIs (orders, revenue, gross profit, active shipments, on-time/delayed rates, inventory value, below-reorder counts, projected stockouts, avg lead time, shipping cost, and inventory turnover), inspect revenue/demand trends, supplier rankings, and recent alerts. Any metric lacking underlying records renders `N/A` rather than fabricated numbers.
- **Products (`/app/products`)**: Create/edit/archive SKU catalog entries, manage procurement cost vs selling price, minimum reorder thresholds, and import/export sanitized CSV files (formula-injection protected).
- **Warehouses (`/app/warehouses`)**: View active hubs on the interactive Leaflet map, inspect storage capacity & utilization, and execute nearest-warehouse geodesic/PostGIS lookups (`GET /warehouses/nearest`).
- **Inventory (`/app/inventory`)**: Record receipts, dispatches, inter-warehouse transfers, and stock adjustments under transactional row locks (negative stock is strictly rejected). Review live **Available Stock**, **Inventory Position**, **Safety Stock**, **Reorder Point (ROP)**, and **EOQ**.
- **Orders (`/app/orders`) & Purchase Orders (`/app/purchase-orders`)**: Reserve available stock atomically on order confirmation, release reserved stock on cancellation, advance fulfillment state (`processing -> packed -> shipped -> delivered`), and receive incoming Purchase Orders directly into warehouse stock.
- **Suppliers (`/app/suppliers`) & Shipments (`/app/shipments`)**: Track supplier lead times and composite reliability scores, and log shipment tracking events.

---

## 3. Predictive ML & Operations Research Modules

- **Demand Forecasting (`/app/forecasting`)**: Select a product SKU and horizon (`7`, `30`, or `90` days) to run recursive forecasts with 95% prediction bands and download forecast CSVs.
- **Pre-Dispatch Shipment Delay Predictor (`/app/delay-prediction`)**: Score either an existing shipment or an ad-hoc pre-dispatch quote for `Late_delivery_risk` probability, risk tier (`low` / `medium` / `high` / `critical`), top contributing factors, and actionable mitigation steps.
- **Route Optimizer (`/app/route-optimizer`)**: Run **Dijkstra** and **A\*** road-graph shortest-path comparisons (with optional blocked road edges) as well as **Google OR-Tools CVRP / VRPTW** multi-stop vehicle routing benchmarked side-by-side against a Nearest-Neighbor baseline.
- **Warehouse Allocation (`/app/warehouse-allocation`)**: Compare **SciPy HiGHS MILP** fulfillment allocation against a Greedy baseline for split vs single-warehouse fulfillment.

---

## 4. Decision Intelligence & Governance

- **Risk Center (`/app/risk-center`)**: Run idempotent risk scans (`Run Risk Scan`) to flag critical stockouts, projected shortages, delayed/high-risk shipments, and capacity constraints; acknowledge or resolve open alerts.
- **Recommendations (`/app/recommendations`)**: Review explainable replenishment and mitigation suggestions. Eligible managers can **Approve** recommendations to atomically generate draft Purchase Orders (or **Reject** with notes).
- **What-If Simulator (`/app/simulator`)**: Simulate 10 disruption scenarios (demand surges/drops, supplier outages, lead-time delays, warehouse closures, fuel/transport shocks, road blockages, vehicle capacity loss, inventory shortages) in isolation without mutating live inventory (`simulated` badge always visible).
- **Reports (`/app/reports`), Model Insights (`/app/model-insights`), Audit Logs (`/app/audit-logs`)**: Export CSV/JSON operational and evaluation reports, inspect bundled ML validation/test metrics and leakage disclosures, and audit tenant activity logs (Admin only).
