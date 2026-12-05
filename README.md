# SupplyMesh AI

**Intelligent Supply Chain Risk Prediction, Demand Forecasting and Logistics Optimization Platform**

> *Predict disruptions. Optimize operations. Deliver smarter.*

SupplyMesh AI is a full-stack, multi-tenant enterprise SaaS decision-support platform combining predictive machine learning (Scikit-learn, XGBoost, SHAP-style explanations), operations research optimization (Google OR-Tools, NetworkX/A*/Dijkstra, SciPy HiGHS MILP), geospatial warehouse analytics (PostGIS), and role-based transactional supply chain workflows.

---

## Core Architecture & Deployment Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Axios, Recharts, Leaflet, React Hook Form + Zod — deployed on **Vercel** ([vercel.json](frontend/vercel.json))
- **Backend**: Python 3.11 / 3.12, FastAPI, Uvicorn, SQLAlchemy 2.x, Alembic, Pydantic v2, `PyJWT`, `pwdlib[argon2]` — deployed on **Render** ([render.yaml](render.yaml))
- **Database**: **Neon Serverless PostgreSQL** + PostGIS (`warehouses.location` geography Point + GIST index)
- **Offline ML & Optimization**: NumPy, Pandas, Scikit-learn, XGBoost, Statsmodels, Joblib, Google OR-Tools, NetworkX, SciPy

```mermaid
flowchart LR
    React["React + TypeScript + Vite (Vercel)"] -->|HTTPS REST + JWT + X-Organization-Id| FastAPI["FastAPI Modular Monolith (Render)"]
    FastAPI -->|SQLAlchemy 2 + psycopg SSL| Neon[("Neon Serverless PostgreSQL + PostGIS")]
    Offline["Offline ML Training (ml/training/)"] -->|.joblib + metadata.json| FastAPI
```

---

## Implemented Modules & Capabilities

1. **Multi-Tenant Authentication & RBAC**: Registration, email verification, password reset, rotating refresh tokens, one-click Read-Only Demo Viewer (`demo-org`), organization workspace onboarding, and backend-enforced RBAC across 6 roles (`administrator`, `supply_chain_manager`, `warehouse_manager`, `logistics_manager`, `data_analyst`, `demo_viewer`).
2. **Executive Analytics Dashboard**: Live SQL-aggregated KPIs (orders, revenue, gross profit, active shipments, on-time/delayed/at-risk delivery rates, inventory value, below-reorder count, projected stockouts, avg lead time, shipping cost, inventory turnover), historical trends, warehouse & supplier rankings, and `N/A` rendering when history is absent.
3. **Operations Core**: Products catalog (SKU management, formula-safe CSV import/export), Warehouses (Leaflet interactive map + PostGIS `ST_Distance` nearest-warehouse queries), Inventory Control (atomic locking, receipts/dispatches/transfers/adjustments, ROP, Safety Stock, EOQ), Customer Orders (state machine + atomic stock reservation/release), Suppliers & Purchase Orders, and Shipments.
4. **Predictive Machine Learning**:
   - **Demand Forecasting (`/api/v1/forecasting/predict`)**: 7/30/90-day recursive horizon forecasts with 95% intervals.
   - **Pre-Dispatch Delay Prediction (`/api/v1/predictions/delay`)**: Pre-dispatch probability scoring, risk level classification, feature attributions, and mitigation recommendations.
5. **Mathematical Optimization**:
   - **Shortest-Path Routing**: Dijkstra vs admissible Haversine A* with road-blockage simulation.
   - **Vehicle Routing (CVRP / VRPTW)**: Google OR-Tools (`PATH_CHEAPEST_ARC` + `GUIDED_LOCAL_SEARCH`) benchmarked side-by-side against Nearest-Neighbor baseline.
   - **Warehouse Allocation**: SciPy HiGHS Mixed-Integer Linear Programming (`milp`) vs Greedy baseline with split/single-source toggles.
6. **Decision Intelligence & Governance**: Supplier weighted reliability scoring, Idempotent Risk Center scans, Manager-Approved Recommendations (creating Draft Purchase Orders), 10-scenario non-destructive What-If Disruption Simulator, JSON/CSV Reports, and Admin Audit Logs.

---

## Real ML Evaluation Benchmarks (DataCo Supply Chain Dataset)

Trained offline via [train_demand_forecast.py](ml/training/train_demand_forecast.py) and [train_delay_classifier.py](ml/training/train_delay_classifier.py) on cleaned DataCo SMART Supply Chain records (`180,519` raw rows; SHA-256 clean hash `fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6`) with strict chronological splits and zero post-outcome leakage.

| Pipeline | Selected Model | Validation Metrics | Test Metrics | Artifact Size |
| :--- | :--- | :--- | :--- | ---: |
| Demand Forecasting (`top 25 SKUs`) | **Linear Regression** | `MAE 3.92`, `RMSE 7.06`, `WAPE 0.2691`, `R² 0.9001` | `MAE 7.64`, `RMSE 10.75`, `WAPE 0.2232`, `R² 0.7610` | `3,196 B` |
| Delay Classification (`non-canceled`) | **Gradient Boosting Classifier** | `Acc 0.6945`, `ROC-AUC 0.7484`, `Brier 0.1887` | `Acc 0.6952`, `F1 0.6699`, `ROC-AUC 0.7419`, `Brier 0.1884` | `86,631 B` |

Full model comparisons, confusion matrices, leakage disclosures, and limitations are documented in [docs/ml-methodology.md](docs/ml-methodology.md) and [docs/model-card.md](docs/model-card.md).

---

## Local API Latency & Throughput Benchmark

Measured locally via [`scripts/benchmark_api.py`](scripts/benchmark_api.py) (`iterations=25`, `concurrency=4`, in-process FastAPI `TestClient` against an isolated temporary SQLite database; production Neon TLS latency will depend on network region).

| Endpoint | Requests | Errors | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | RPS |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `GET /health` | 25 | 0 | 18.51 | 17.75 | 31.74 | 34.53 | 209.48 |
| `GET /api/v1/dashboard/summary` | 25 | 0 | 60.81 | 56.28 | 89.07 | 93.62 | 63.69 |
| `POST /api/v1/forecasting/predict` (7d) | 25 | 0 | 193.47 | 183.41 | 262.46 | 291.79 | 19.77 |
| `POST /api/v1/predictions/delay` | 25 | 0 | 87.33 | 87.57 | 109.39 | 113.61 | 43.73 |
| `POST /api/v1/optimization/routes` (2 stops)* | 25 | 0 | 6254.08 | 6324.39 | 7284.43 | 7706.20 | 0.60 |
| `POST /api/v1/simulations` | 25 | 0 | 101.59 | 108.34 | 187.76 | 198.80 | 38.04 |

*\*`POST /api/v1/optimization/routes` executes OR-Tools `GUIDED_LOCAL_SEARCH` with a configured 5-second local search budget (`time_limit_seconds=5`), explaining the ~6.2s mean runtime.*

---

## Local Development Setup (No Docker Required)

### 1. Backend (FastAPI + Neon PostgreSQL)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Populate DATABASE_URL (Neon pooled), DIRECT_DATABASE_URL (Neon direct), and JWT_SECRET_KEY in backend/.env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

### 3. Quality & Test Suites
```powershell
# Backend lint & 18 unit/integration/E2E tests (uses isolated temp SQLite fixtures; never mutates Neon)
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe -v

# Frontend lint, format, typecheck, Vitest unit tests, production build & Playwright E2E
cd frontend
npm run lint
npm run format:check
npm run typecheck
npm test -- --run
npm run build
npm run test:e2e
```

---

## Documentation Index

- [Architecture & Multi-Tenant Design](docs/architecture.md)
- [Database Schema & PostGIS Spatial Layer](docs/database-schema.md)
- [Data Dictionary](docs/data-dictionary.md)
- [REST API Documentation](docs/api-documentation.md)
- [ML Methodology & Feature Engineering](docs/ml-methodology.md)
- [ML Model Cards](docs/model-card.md)
- [Optimization & Inventory Algorithms](docs/algorithms.md)
- [User Guide](docs/user-guide.md)
- [Security Architecture](docs/security.md)
- [Neon + Render + Vercel Deployment Guide](docs/deployment.md)

---

## License

MIT — see [LICENSE](LICENSE).
