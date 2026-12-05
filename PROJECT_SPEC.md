# PROJECT SPECIFICATION: SupplyMesh AI

**Full Title:** SupplyMesh AI – Intelligent Supply Chain Risk Prediction, Demand Forecasting and Logistics Optimization Platform  
**Tagline:** Predict disruptions. Optimize operations. Deliver smarter.  
**Project Type:** Enterprise SaaS Decision-Support Platform  
**Domain:** Supply Chain Management, Logistics, Artificial Intelligence, Machine Learning, and Operations Research  

---

## 1. Executive Summary & Problem Statement

Modern businesses face interrelated supply chain disruptions:
- Inaccurate product demand forecasting
- Unexpected inventory shortages and excess holding costs
- Delayed customer deliveries and unreliable suppliers
- Inefficient delivery routes and rising transportation costs
- Limited cross-operational visibility and inability to simulate disruption impact before acting

SupplyMesh AI unifies predictive machine learning, operational analytics, mathematical optimization, and multi-tenant enterprise workflows into a single decision-support platform.

### Core Objectives
1. Predict future product demand (7-, 30-, and 90-day horizons) with statistical baselines and ML models.
2. Identify potential inventory shortages and compute reorder points, safety stock, and EOQ.
3. Generate manager-approved inventory replenishment recommendations.
4. Predict shipment delay probability before dispatch with SHAP/model explanations.
5. Evaluate supplier performance and reliability using transparent weighted scoring.
6. Optimize vehicle routes (Dijkstra, A*, Nearest Neighbor, OR-Tools CVRP/VRPTW) and warehouse allocation (Greedy + Linear/MILP).
7. Simulate supply chain disruption scenarios ("What-If Simulator") without mutating operational data.
8. Generate explainable, actionable recommendations across all modules.
9. Provide an enterprise-grade multi-tenant analytics dashboard.
10. Deploy using **Vercel** (Frontend), **Render** (Backend), and **Neon** (Serverless PostgreSQL + PostGIS).

---

## 2. Technology Stack (Neon-Adapted)

### Frontend
- React 18+, TypeScript, Vite, Tailwind CSS, shadcn/ui component primitives
- React Router, TanStack Query, Axios, Recharts, Leaflet / React-Leaflet
- React Hook Form, Zod, Lucide React

### Backend
- Python 3.11 / 3.12 (compatible across local Python 3.11.9 and Render Python 3.12)
- FastAPI, Uvicorn, Pydantic v2, Pydantic Settings
- SQLAlchemy 2.x, Alembic, `psycopg` (PostgreSQL v3 driver)
- First-party Authentication: `PyJWT` (access & refresh tokens) + Argon2/bcrypt password hashing (`pwdlib[argon2]`) backed by Neon PostgreSQL

### Database
- **Neon Serverless PostgreSQL** (only relational database; Supabase removed per project directive)
- **PostGIS** extension enabled in Neon for spatial distance and nearest-warehouse queries
- Separate pooled runtime `DATABASE_URL` and direct `DIRECT_DATABASE_URL` (for Alembic migrations) with `sslmode=require`

### Machine Learning & Optimization
- NumPy, Pandas, Scikit-learn, XGBoost, Statsmodels, SHAP, Joblib
- Google OR-Tools, NetworkX, SciPy

### Testing, Linting & DevOps
- Backend: Pytest, Ruff
- Frontend: Vitest, Testing Library, Playwright, ESLint, Prettier, TypeScript (`tsc`)
- CI/CD: GitHub Actions (`.github/workflows/ci.yml`)
- Deployment: Vercel (Frontend), Render Web Service (Backend), Neon (Database)

---

## 3. Architecture Overview

SupplyMesh AI follows a **Modular Monolithic Architecture**:
- **Frontend SPA (Vercel)** communicates exclusively with **FastAPI (`/api/v1`)** over HTTPS.
- **First-Party Auth & RBAC**: FastAPI issues and verifies signed JWT access/refresh tokens (`PyJWT`), stores salted Argon2 password hashes in Neon (`users`), supports email verification / password reset token workflows, and enforces organization-scoped RBAC on every protected endpoint.
- **Layered Backend**:
  1. `api/v1/endpoints/` — HTTP routes, request validation, rate-limiting hooks, RBAC dependencies
  2. `schemas/` — Pydantic v2 request/response contracts
  3. `services/` — Business logic, transactional inventory/order workflows, simulation engine
  4. `repositories/` — Tenant-isolated SQLAlchemy 2.x queries (`organization_id` scoped)
  5. `models/` — SQLAlchemy ORM definitions mapped to Neon PostgreSQL
  6. `ml/inference/` — Lightweight inference pipelines loaded from versioned `.joblib` + `.json` metadata artifacts
  7. `optimization/` — Dijkstra, A*, OR-Tools VRP, and SciPy/OR-Tools warehouse allocation solvers
  8. `core/` & `db/` — Config, security, JWT/RBAC dependencies, Neon connection pooling
- **Offline ML Training (`ml/`)**: Training, walk-forward/chronological evaluation, and artifact serialization happen offline in `ml/training/`. Render deploys only lightweight inference pipelines and metadata.

---

## 4. Multi-Tenancy & Role-Based Access Control (RBAC)

Every operational table carries `organization_id` (UUID). Cross-organization foreign keys and IDOR access are blocked in both repository queries and service validation.

| Role | Scope & Permissions |
| :--- | :--- |
| **Administrator** | Manage organization settings, members/roles, products, warehouses, audit logs, all analytics |
| **Supply Chain Manager** | Manage suppliers, orders, purchase orders, review forecasts, approve replenishment recommendations, analyze risks |
| **Warehouse Manager** | Manage inventory, record stock movements, warehouse stock levels, reorder alerts, reservations |
| **Logistics Manager** | Manage shipments & vehicles, predict shipment delays, optimize routes, monitor delivery costs |
| **Data Analyst** | Read analytics/reports, inspect ML predictions, run forecasting & what-if simulations, export authorized reports |
| **Demo Viewer** | Read-only access to an isolated demonstration organization (`demo-org`); all mutations blocked |

---

## 5. Application Modules (17 Modules)

1. **Authentication & Onboarding**: Registration, login, email verification flow, password reset flow, token refresh, profile, organization creation, role-based nav, Demo mode.
2. **Executive Dashboard**: Real SQL-aggregated KPIs (orders, revenue, gross profit, active shipments, on-time/delayed/at-risk rates, inventory value, low-stock, projected stockouts, avg lead time, avg shipping cost, inventory turnover), charts, filters, recommendations.
3. **Product Management**: SKU CRUD, archival/soft delete, dimensions/weight, thresholds, CSV import/export with formula-injection protection.
4. **Warehouse Management**: Coordinates, capacity/utilization, stock levels, PostGIS nearest-warehouse spatial queries.
5. **Inventory Management**: Stock on hand, reserved, available, inventory position, safety stock, ROP, EOQ, transactional movements, receipts/transfers/adjustments.
6. **Order Management**: Lifecycle (`Pending -> Confirmed -> Processing -> Packed -> Shipped -> Delivered`, plus `Cancelled` / `Returned`), atomic stock reservation & release.
7. **Demand Forecasting**: 7/30/90-day horizons comparing Naive, Seasonal Naive, Moving Average, Linear/Ridge Regression, Random Forest, Gradient Boosting, XGBoost, Holt-Winters, SARIMA using leak-free lag/rolling features and MAE/RMSE/WAPE/SMAPE/R².
8. **Shipment Delay Prediction**: Binary classification comparing Dummy, Logistic Regression, KNN, Decision Tree, Random Forest, Naive Bayes, Linear/Calibrated SVM, Gradient Boosting, XGBoost with chronological split, group isolation, calibrated probabilities, risk tiers (`<0.30` Low, `0.30–<0.60` Medium, `0.60–<0.80` High, `>=0.80` Critical), and SHAP explanations.
9. **Supplier Intelligence**: Weighted reliability score (35% on-time, 25% quality, 20% lead-time consistency, 10% cost, 10% fulfillment), configurable weights, insufficient-data indicators.
10. **Shipment Management**: Order-to-shipment mapping, shipping modes, carriers, explicitly labeled tracking events, delay risk integration.
11. **Intelligent Route Optimization**: Dijkstra, A*, Nearest Neighbor baseline, OR-Tools CVRP & VRPTW, geodesic vs. OSM-derived road distances clearly labeled, Leaflet visualization.
12. **Warehouse Allocation Optimization**: Greedy baseline vs. Linear/MILP optimization (`SciPy` / `OR-Tools`) respecting stock, capacity, distance, deadlines, and unsplittable order constraints.
13. **Supply Chain Risk Center**: Idempotent alert generation (`Open -> Acknowledged -> In Progress -> Resolved`) across delays, shortages, overstock, supplier risk, POs, costs, capacity.
14. **What-If Supply Chain Simulator**: 10 non-destructive disruption scenarios comparing baseline vs. scenario costs, stockouts, impacted orders, and mitigations.
15. **Intelligent Recommendation Engine**: Evidence-backed recommendations requiring explicit manager approval before creating POs or mutating operational records.
16. **Reports & Analytics**: Filtered CSV/printable reports across sales, inventory, forecasts, suppliers, warehouses, shipments, risks, routes, simulations, and ML metrics.
17. **ML Model Monitoring (Model Insights)**: Model versions, dataset hashes, validation/test metrics, confusion matrix, ROC/PR curves, feature importance, SHAP, and limitations.

---

## 6. Datasets & Provenance Policy

- **Primary Historical Dataset**: DataCo SMART Supply Chain (~180,519 order lines, 53 columns) for historical orders, sales, delay classification, and observed demand forecasting.
- **Secondary Benchmark Datasets**: Olist Brazilian E-Commerce (seller/freight/delivery benchmark) and M5 Forecasting (seasonal/hierarchical forecasting benchmark) — kept strictly separate from DataCo organizations.
- **Geographical Data**: OpenStreetMap-derived road graph where applicable; geodesic distance explicitly labeled when used as demonstration fallback.
- **Synthetic Operational Data**: Deterministic seeded generation (`seed=42`) for warehouses, vehicles, inventory levels, POs, supplier defects, fuel/operating costs, and simulated tracking events.
- **Provenance Tagging**: Every generated/imported record carries `data_source` in `{'historical_public', 'synthetic', 'user_entered', 'model_predicted', 'simulated'}`.
- **PII Removal**: Customer names, emails, passwords, and street addresses are stripped before ingestion; only anonymized customer codes and aggregate geography are stored.

---

## 7. Security, Performance & MVP Acceptance Criteria

### Security
- Argon2 password hashing, PyJWT HS256/RS256 token verification (`exp`, `iss`, `aud`), refresh token rotation/revocation.
- Organization membership & RBAC enforced on every endpoint and repository query.
- Numeric/Decimal financial columns, probability `[0, 1]` check constraints, parameterized SQLAlchemy queries, strict CORS allowlist, request size limits, rate limiting on expensive ML/optimization routes, CSV formula-injection neutralization (`=`, `+`, `-`, `@` prefix escaping), audit logging.

### Performance (Student / Free-Tier Friendly)
- Server-side pagination, SQL aggregation, composite indexes on `(organization_id, status/created_at/date)`.
- Single Uvicorn worker on Render free/starter tier; small `.joblib` artifacts; bounded optimization solver time limits; Neon pooled connections with conservative SQLAlchemy pool size (`pool_size=5, max_overflow=5`); frontend cold-start loading/retry UX.

### MVP Acceptance Criteria
- Users authenticate with Neon-backed accounts + Demo Viewer mode.
- Strict multi-tenant isolation across organizations.
- Full CRUD & transactional workflows for products, warehouses, inventory, orders, purchase orders, suppliers, and shipments.
- Real trained demand forecasting & delay classification models serving predictions with genuine metrics.
- Working optimization (Dijkstra, A*, OR-Tools VRP, Warehouse Allocation) and What-If Simulator.
- Zero fabricated KPIs or model metrics; reproducible tests, migrations, and deployment configs.
