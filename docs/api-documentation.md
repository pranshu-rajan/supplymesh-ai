# REST API Contract (`/api/v1`)

All protected endpoints require `Authorization: Bearer <access_token>` and enforce `organization_id` membership (via `X-Organization-Id` header or user's active organization context) plus role-based permissions.

## 1. Conventions
- **Base Prefix**: `/api/v1` (except root probes `GET /health`, `GET /ready`)
- **Pagination**: Query params `page` (default `1`), `page_size` (default `20`, max `100`), `sort_by`, `sort_dir` (`asc` | `desc`). Response envelope:
  ```json
  { "items": [], "total": 0, "page": 1, "page_size": 20, "total_pages": 0 }
  ```
- **Error Envelope**:
  ```json
  { "error": { "code": "VALIDATION_ERROR", "message": "...", "details": {} } }
  ```
- **Max Request Size**: Enforced middleware cap (`10 MB` default, `5 MB` for CSV imports).

---

## 2. Endpoint Inventory

### Health & Auth
- `GET /health` — Liveness probe (no DB required)
- `GET /ready` — Readiness probe (verifies Neon DB connectivity + ML artifact compatibility)
- `POST /api/v1/auth/register` — Register user (Neon `users` + `profiles`)
- `POST /api/v1/auth/login` — Issue JWT access & refresh tokens
- `POST /api/v1/auth/refresh` — Rotate refresh token
- `POST /api/v1/auth/logout` — Revoke refresh token
- `POST /api/v1/auth/verify-email` — Confirm verification token
- `POST /api/v1/auth/forgot-password` — Generate password reset token
- `POST /api/v1/auth/reset-password` — Reset password using token
- `POST /api/v1/auth/demo` — Issue read-only Demo Viewer session for `demo-org`
- `GET /api/v1/me` — Current user profile + memberships + active role
- `PATCH /api/v1/me` — Update current user profile
- `GET /api/v1/organizations` / `POST /api/v1/organizations`
- `GET /api/v1/members` / `PATCH /api/v1/members/{id}`

### Dashboard
- `GET /api/v1/dashboard/summary`
- `GET /api/v1/dashboard/trends`
- `GET /api/v1/dashboard/delivery-performance`
- `GET /api/v1/dashboard/inventory-risk`
- `GET /api/v1/dashboard/recommendations`

### Products & Warehouses
- `GET /api/v1/products` | `POST /api/v1/products` | `GET /api/v1/products/{id}` | `PATCH /api/v1/products/{id}` | `DELETE /api/v1/products/{id}` (soft archive)
- `GET /api/v1/warehouses` | `POST /api/v1/warehouses` | `GET /api/v1/warehouses/{id}` | `PATCH /api/v1/warehouses/{id}` | `GET /api/v1/warehouses/{id}/inventory`

### Inventory
- `GET /api/v1/inventory`
- `GET /api/v1/inventory/movements`
- `POST /api/v1/inventory/receive`
- `POST /api/v1/inventory/transfer`
- `POST /api/v1/inventory/adjust`
- `GET /api/v1/inventory/low-stock`
- `GET /api/v1/inventory/reorder-recommendations`

### Orders, Suppliers & Purchase Orders
- `GET /api/v1/orders` | `POST /api/v1/orders` | `GET /api/v1/orders/{id}` | `PATCH /api/v1/orders/{id}/status` | `POST /api/v1/orders/{id}/allocate` | `POST /api/v1/orders/{id}/cancel`
- `GET /api/v1/suppliers` | `POST /api/v1/suppliers` | `GET /api/v1/suppliers/{id}` | `PATCH /api/v1/suppliers/{id}` | `GET /api/v1/suppliers/{id}/performance` | `GET /api/v1/suppliers/{id}/risk-score`
- `GET /api/v1/purchase-orders` | `POST /api/v1/purchase-orders` | `GET /api/v1/purchase-orders/{id}` | `POST /api/v1/purchase-orders/{id}/receive`

### ML Forecasting, Shipments & Delay Prediction
- `POST /api/v1/forecasting/predict` | `GET /api/v1/forecasting/history` | `GET /api/v1/forecasting/products/{id}` | `GET /api/v1/forecasting/model-metrics`
- `GET /api/v1/shipments` | `POST /api/v1/shipments` | `GET /api/v1/shipments/{id}` | `PATCH /api/v1/shipments/{id}/status` | `POST /api/v1/shipments/{id}/events`
- `POST /api/v1/predictions/delay` | `POST /api/v1/predictions/delay/batch` | `GET /api/v1/predictions/shipments/{id}` | `GET /api/v1/predictions/model-metrics`

### Optimization, Risks, Recommendations & Simulation
- `POST /api/v1/optimization/shortest-path` | `POST /api/v1/optimization/routes` | `POST /api/v1/optimization/warehouse-allocation` | `GET /api/v1/optimization/routes/{id}`
- `GET /api/v1/risks` | `GET /api/v1/risks/summary` | `PATCH /api/v1/risks/{id}/status` | `POST /api/v1/risks/{id}/assign`
- `GET /api/v1/recommendations` | `POST /api/v1/recommendations/{id}/approve` | `POST /api/v1/recommendations/{id}/reject`
- `POST /api/v1/simulations` | `GET /api/v1/simulations` | `GET /api/v1/simulations/{id}` | `GET /api/v1/simulations/{id}/comparison`

### Reports, Models, Imports & Audit
- `GET /api/v1/reports/{report_type}`
- `GET /api/v1/models` | `GET /api/v1/models/{id}/metrics` | `GET /api/v1/models/{id}/feature-importance`
- `POST /api/v1/imports` | `GET /api/v1/imports/{id}`
- `GET /api/v1/audit-logs`
