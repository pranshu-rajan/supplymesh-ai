# TASKS: SupplyMesh AI Implementation Checklist

Legend: `[ ]` Pending | `[/]` In Progress | `[x]` Completed

---

## Phase 1: Planning and Foundation
- [x] Inspect workspace and local toolchain (`Python 3.11.9`, `Node v24.13.0`, `npm 11.16.0`, `Git 2.56.1`)
- [x] Create `PROJECT_SPEC.md` (adapted for Neon PostgreSQL + first-party JWT auth)
- [x] Create `TASKS.md` live phase-wise checklist
- [x] Prepare planning & architecture documents in `docs/`:
  - [x] `docs/architecture.md` (Architecture overview, sequence diagrams, Neon + Render + Vercel topology, risk register, MVP scope)
  - [x] `docs/database-schema.md` (Full ER diagram, table specs, indexes, constraints)
  - [x] `docs/data-dictionary.md` (Dataset mapping, DataCo/Olist/M5 boundaries, provenance plan)
  - [x] `docs/api-documentation.md` (REST `/api/v1` contract, auth, pagination, error schemas)
  - [x] `docs/security.md` (JWT auth, RBAC matrix, tenant isolation, CSV/input hardening)
  - [x] `docs/deployment.md` (Neon, Render, Vercel, local dev setup)
- [x] Initialize monorepo folder structure (`frontend/`, `backend/`, `ml/`, `data/`, `scripts/`, `docs/`, `.github/workflows/`)
- [x] Create root configuration files (`.gitignore`, `LICENSE`, `README.md`, `render.yaml`, `.github/workflows/ci.yml`)
- [x] Create FastAPI backend skeleton (`app/main.py`, `app/core/config.py`, `/health`, `/ready`, `requirements.txt`, `.env.example`, Ruff & Pytest config)
- [x] Create React + TypeScript + Vite + Tailwind frontend skeleton (`package.json`, `vite.config.ts`, `tsconfig.json`, `vercel.json`, `.env.example`, ESLint, Prettier, Vitest, base layout & route stubs)
- [x] Run Phase 1 verification (backend lint + pytest, frontend lint + typecheck + vitest + production build)

## Phase 2: Database and Authentication (Neon PostgreSQL)
- [x] Implement SQLAlchemy 2.x base, Neon SSL session management, and all core ORM models (`users`, `refresh_tokens`, `organizations`, `profiles`, `organization_members`, operational & ML tables)
- [x] Configure Alembic (`alembic.ini`, `env.py`) and generate initial migration with UUID PKs, FKs, check constraints, PostGIS, and composite indexes
- [x] Implement first-party JWT authentication (`PyJWT` access + refresh tokens, Argon2 hashing, email verification & password reset tokens, Demo Viewer login)
- [x] Implement `/api/v1/auth/*`, `/api/v1/me`, `/api/v1/organizations`, `/api/v1/members` endpoints and backend RBAC dependencies
- [x] Build frontend auth context, protected routes, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/onboarding`, `/app/profile`, `/app/settings`
- [x] Write & run Phase 2 unit + integration tests (auth flows, RBAC, tenant isolation)

## Phase 3: Core Business Modules
- [x] Implement Products & Categories API + `/app/products` (CRUD, archive, search/filter/sort/pagination, CSV import/export)
- [x] Implement Warehouses API + `/app/warehouses` (CRUD, PostGIS nearest-warehouse query, utilization)
- [x] Implement Suppliers & Purchase Orders API + `/app/suppliers`, `/app/suppliers/:id`, `/app/purchase-orders`
- [x] Implement Inventory API + `/app/inventory` (atomic receipts, transfers, adjustments, ROP/safety stock/EOQ calculations)
- [x] Implement Orders API + `/app/orders`, `/app/orders/:id` (state machine, atomic stock reservation & release on cancellation)
- [x] Implement Shipments API + `/app/shipments`, `/app/shipments/:id` (tracking timeline, simulated vs manual events)
- [x] Implement Executive Dashboard API (`/api/v1/dashboard/*`) & `/app/dashboard` (real SQL aggregations, Recharts, filters)
- [x] Write & run Phase 3 unit + integration tests

## Phase 4: Machine Learning Pipeline & Model Insights
- [x] Implement data pipeline scripts (`scripts/inspect_dataset.py`, `scripts/clean_dataset.py`, `scripts/generate_demo_data.py`, `scripts/seed_database.py`, `scripts/validate_models.py`)
- [x] Implement Demand Forecasting training & evaluation pipeline (`ml/training/train_demand_forecast.py`) comparing all 10 models with leak-free chronological validation
- [x] Implement Shipment Delay Classifier training & evaluation pipeline (`ml/training/train_delay_classifier.py`) comparing all 9 models with chronological/order-grouped splits & calibration
- [x] Serialize lightweight `.joblib` artifacts + metadata `.json` into `backend/app/ml/artifacts/`
- [x] Implement Forecasting & Delay Prediction inference services, `/api/v1/forecasting/*`, `/api/v1/predictions/*`, `/api/v1/models/*`
- [x] Connect `/app/forecasting`, `/app/delay-prediction`, `/app/model-insights` pages with SHAP explanations & genuine metrics
- [x] Write & run Phase 4 ML validation & API tests

## Phase 5: Optimization & Logistics Algorithms
- [x] Implement `backend/app/optimization/shortest_path.py` (Dijkstra & A* with adjacency list & min-heap)
- [x] Implement `backend/app/optimization/vehicle_routing.py` (Nearest Neighbor baseline + OR-Tools CVRP/VRPTW)
- [x] Implement `backend/app/optimization/warehouse_allocation.py` (Greedy baseline + Linear/MILP solver)
- [x] Implement `/api/v1/optimization/*` endpoints & persistence (`route_plans`, `route_stops`)
- [x] Connect `/app/route-optimizer` (Leaflet map + metrics comparison) and `/app/warehouse-allocation`
- [x] Write & run Phase 5 algorithm correctness & solver feasibility tests

## Phase 6: Advanced Intelligence, Risk Center & Simulator
- [x] Implement Supplier Intelligence reliability scoring & configurable weights
- [x] Implement Risk Center idempotent alert engine + `/api/v1/risks/*` + `/app/risk-center`
- [x] Implement Recommendation Engine + `/api/v1/recommendations/*` + `/app/recommendations` (manager approval workflow)
- [x] Implement What-If Supply Chain Simulator (10 deterministic disruption scenarios) + `/api/v1/simulations/*` + `/app/simulator`
- [x] Implement Reports & CSV/Printable Exports + `/app/reports` + `/app/audit-logs`
- [x] Write & run Phase 6 unit & integration tests

## Phase 7: Frontend Refinement & Accessibility
- [x] Complete responsive desktop/tablet/mobile layouts, dark/light themes, collapsible sidebar, org selector, notifications
- [x] Polish Leaflet maps, Recharts interactions, skeleton loaders, empty/error states, cold-start retry banner
- [x] Verify every implemented UI control connects to real APIs and clearly badges simulated/demo features

## Phase 8: End-to-End Testing, Benchmarking & Deployment Readiness
- [x] Run full Pytest suite (unit + PostgreSQL integration), Vitest suite, and Playwright E2E suite (all 12 core workflows + negative tenant tests)
- [x] Run small-workload API load test & record genuine latency/error benchmarks in `README.md`
- [x] Finalize `docs/ml-methodology.md`, `docs/model-card.md`, `docs/algorithms.md`, `docs/user-guide.md`, and `README.md`
- [x] Verify CI pipeline parity, production builds, and Neon/Render/Vercel deployment guides
