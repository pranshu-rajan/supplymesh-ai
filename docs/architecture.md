# Architecture Overview, Implementation Plan, Risk Register & MVP Scope

## 1. System Architecture Overview

SupplyMesh AI uses a **Modular Monolithic Architecture** backed exclusively by **Neon Serverless PostgreSQL** (with PostGIS enabled).

```mermaid
flowchart TB
    User["Enterprise User / Demo Viewer"]
    subgraph Vercel["Frontend (Vercel - React + Vite + TS)"]
        UI["Pages & Components (Tailwind + shadcn/ui + Recharts + Leaflet)"]
        Query["TanStack Query + Axios Client + Auth Context"]
    end

    subgraph Render["Backend API (Render Web Service - FastAPI)"]
        API["API Layer (/api/v1/*) + RBAC Dependencies"]
        Services["Business Services (Orders, Inventory, Risk, Recommendations, Simulator)"]
        MLInf["ML Inference Service (.joblib + metadata.json)"]
        Opt["Optimization Engine (Dijkstra, A*, OR-Tools VRP, SciPy MILP)"]
        Repos["Tenant-Isolated Repositories (SQLAlchemy 2.x)"]
        Auth["First-Party Auth (PyJWT + Argon2 Password Hashing)"]
    end

    subgraph Neon["Database (Neon Serverless PostgreSQL + PostGIS)"]
        PG[("Multi-Tenant Operational & ML Tables\nUUID PKs, NUMERIC, JSONB, PostGIS")]
    end

    subgraph OfflineML["Offline ML Training (Local / CI)"]
        Train["train_demand_forecast.py & train_delay_classifier.py"]
        Datasets["DataCo / Olist / M5 + Seeded Synthetic Data"]
    end

    User --> UI
    UI --> Query
    Query -->|"HTTPS REST + Bearer JWT"| API
    API --> Auth
    API --> Services
    Services --> MLInf
    Services --> Opt
    Services --> Repos
    Repos -->|"SSL Pooled psycopg"| PG
    Datasets --> Train
    Train -->|"Versioned .joblib + .json"| MLInf
```

### Key Architectural Decisions
1. **Neon-Only Database & First-Party Auth**: All relational, spatial (PostGIS), operational, ML metadata, and user authentication records live in Neon PostgreSQL. FastAPI manages registration, Argon2 password hashing, email verification/password reset token flows, and `PyJWT` access/refresh token issuance and verification directly—eliminating external auth lock-in while maintaining strict JWT signature, `exp`, `iss`, and `aud` validation.
2. **Offline Training, Lightweight Inference**: Heavy model training (XGBoost, SARIMA, SHAP evaluation, walk-forward CV) runs offline in `ml/training/`. Only compact serialized pipelines (`.joblib`) and metadata JSON manifests are deployed with the Render backend.
3. **Strict Multi-Tenancy**: Every tenant-owned record carries `organization_id`. Repositories filter every query by `organization_id`, and services verify cross-entity ownership (e.g., an order cannot reference a warehouse or product from another organization).
4. **Transactional Safety**: Inventory reservations, order confirmations, cancellations, transfers, and PO receipts execute inside explicit SQLAlchemy database transactions with row-level locking (`SELECT ... FOR UPDATE`) to prevent overselling or negative stock.

---

## 2. Detailed Implementation Plan (8 Phases)

| Phase | Scope | Exit Gate |
| :--- | :--- | :--- |
| **Phase 1: Planning & Foundation** | `PROJECT_SPEC.md`, `TASKS.md`, architecture/schema/API/deployment docs, monorepo layout, FastAPI + React skeletons, CI/CD, linters | Backend Ruff+Pytest & Frontend ESLint+TSC+Vitest+Build pass |
| **Phase 2: Database & Auth** | SQLAlchemy 2.x models, Alembic initial migration for Neon+PostGIS, Argon2 + PyJWT auth, organizations, RBAC, Demo Viewer mode, Auth UI | Auth & tenant isolation tests pass on PostgreSQL |
| **Phase 3: Core Business Modules** | Products, Warehouses (PostGIS), Suppliers, Purchase Orders, Inventory (ROP/EOQ/safety stock), Orders, Shipments, Executive Dashboard | Transactional order/inventory/PO integration tests pass |
| **Phase 4: Machine Learning** | DataCo inspection/cleaning, feature engineering, 10 demand forecast models + 9 delay classifiers, genuine evaluation, `.joblib` artifacts, Model Insights UI | `validate_models.py` passes schema & metric checks; API predictions persist |
| **Phase 5: Optimization Engine** | Dijkstra, A*, Nearest Neighbor, OR-Tools CVRP/VRPTW, Greedy + MILP warehouse allocation, Leaflet Route Optimizer UI | Algorithm unit tests & solver feasibility tests pass |
| **Phase 6: Advanced Intelligence** | Weighted Supplier Reliability, Idempotent Risk Center, Manager-Approved Recommendation Engine, 10-scenario What-If Simulator, Reports & Exports | Scenario comparison & idempotent alert tests pass |
| **Phase 7: Frontend Refinement** | Responsive polish, dark/light theme, accessibility, cold-start retry banner, complete API wiring across all 27 routes | Zero dead controls; Vitest UI tests pass |
| **Phase 8: E2E, Benchmarks & Deploy** | Playwright 12-workflow E2E + negative tenant tests, API load benchmarks, final docs/model cards, Neon/Render/Vercel verification | All CI checks & E2E tests pass |

---

## 3. Folder Structure

```text
SupplyMesh-AI/
├── .github/workflows/ci.yml
├── backend/
│   ├── alembic/
│   ├── app/
│   │   ├── api/v1/endpoints/
│   │   ├── core/ (config.py, security.py, dependencies.py)
│   │   ├── db/ (base.py, session.py)
│   │   ├── ml/ (inference/, artifacts/)
│   │   ├── models/
│   │   ├── optimization/ (shortest_path.py, vehicle_routing.py, warehouse_allocation.py)
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── utils/
│   │   └── main.py
│   ├── tests/
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── contexts/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── lib/
│   │   ├── pages/
│   │   ├── routes/
│   │   ├── services/
│   │   ├── types/
│   │   ├── utils/
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── tests/
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── vercel.json
│   └── .env.example
├── ml/
│   ├── artifacts/
│   ├── evaluation/
│   ├── experiments/
│   ├── features/
│   ├── notebooks/
│   ├── pipelines/
│   ├── preprocessing/
│   ├── training/ (train_demand_forecast.py, train_delay_classifier.py)
│   └── requirements-training.txt
├── data/
│   ├── processed/
│   ├── raw/
│   ├── synthetic/
│   └── README.md
├── docs/
├── scripts/
├── render.yaml
├── PROJECT_SPEC.md
├── TASKS.md
├── README.md
└── LICENSE
```

---

## 4. Risk Register

| Risk | Likelihood | Impact | Mitigation |
| :--- | :--- | :--- | :--- |
| **Render Free-Tier Memory (512 MB) Exhaustion** | High | High | Single Uvicorn worker, lightweight `.joblib` models, no training in backend, bounded OR-Tools time limits & node caps (`<= 50` stops) |
| **Render Cold Starts Causing Frontend Timeouts** | High | Medium | Axios retry/backoff on `/health` wake-up + clear UI "Waking backend service..." indicator |
| **Neon Connection Pool Exhaustion / Idle Drop** | Medium | High | Conservative SQLAlchemy pool (`pool_size=5, max_overflow=5, pool_pre_ping=True, pool_recycle=300`) + pooled runtime URL vs direct migration URL |
| **ML Target Leakage in Demand / Delay Models** | Medium | High | Strict chronological splits, shifted lags (`lag >= 1`), order-grouped splits for line items, exclusion of `actual_delivery_date` & post-dispatch fields |
| **Cross-Tenant IDOR Vulnerabilities** | Low | Critical | Mandatory `organization_id` filter in all repository methods + service-level entity ownership checks + negative integration tests |
| **External Dataset Download / Size Issues** | Medium | Medium | Git-ignore `data/raw/`, build deterministic seeded synthetic + curated demo subset generator (`seed=42`) so tests/demo never depend on manual Kaggle fetch |
| **CSV Formula Injection on Export** | Medium | Medium | Prefix cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r` with `'` in export serializer |

---

## 5. MVP Scope Definition

The MVP is complete when all core operational, analytical, and predictive paths work end-to-end with real data:
- **Included in MVP**: Neon PostgreSQL schema & migrations, first-party JWT auth + Demo Viewer mode, 6-role RBAC, Products/Warehouses/Inventory/Orders/Suppliers/POs/Shipments, Executive Dashboard with SQL aggregations, trained Demand Forecasting (best classical/tree model + baselines) & Delay Classification (calibrated classifier + SHAP/feature attribution), Dijkstra/A*/OR-Tools VRP & Greedy/MILP Warehouse Allocation, Supplier Reliability Scoring, Idempotent Risk Center, Manager-Approved Recommendations, 10-scenario deterministic What-If Simulator, Reports/CSV Export, Model Insights page, CI/CD, and Deployment configs.
- **Deferred Post-MVP**: Deep learning LSTM forecasting, Monte Carlo probabilistic simulations, Upstash Redis caching, MLflow tracking server, live external carrier GPS webhooks, background job workers.
