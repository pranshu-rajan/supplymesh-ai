# Database Schema & ER Diagram (Neon Serverless PostgreSQL + PostGIS)

All primary keys use `UUID` (`gen_random_uuid()`). All financial amounts use `NUMERIC(14, 2)` or `NUMERIC(14, 4)`. All timestamps use `TIMESTAMPTZ` (UTC). Every tenant-owned operational table includes `organization_id` referencing `organizations(id)`.

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    organizations ||--o{ organization_members : has
    users ||--o{ organization_members : joins
    users ||--o| profiles : owns
    users ||--o{ refresh_tokens : holds

    organizations ||--o{ categories : owns
    organizations ||--o{ products : owns
    categories ||--o{ products : classifies
    organizations ||--o{ suppliers : owns
    suppliers ||--o{ supplier_products : supplies
    products ||--o{ supplier_products : sourced_via
    suppliers ||--o{ supplier_performance : evaluated_in

    organizations ||--o{ warehouses : operates
    warehouses ||--o{ inventory : stores
    products ||--o{ inventory : stocked_as
    warehouses ||--o{ inventory_movements : logs
    products ||--o{ inventory_movements : tracks

    organizations ||--o{ customers : serves
    customers ||--o{ orders : places
    warehouses ||--o{ orders : fulfills
    orders ||--o{ order_items : contains
    products ||--o{ order_items : ordered_in

    suppliers ||--o{ purchase_orders : receives
    warehouses ||--o{ purchase_orders : receives_at
    purchase_orders ||--o{ purchase_order_items : details

    organizations ||--o{ vehicles : owns
    orders ||--o{ shipments : shipped_via
    warehouses ||--o{ shipments : originates_from
    shipments ||--o{ shipment_events : records
    shipments ||--o{ shipment_predictions : scored_by

    products ||--o{ demand_history : records
    products ||--o{ demand_forecasts : predicted_for
    model_versions ||--o{ demand_forecasts : generates
    model_versions ||--o{ shipment_predictions : generates

    warehouses ||--o{ route_plans : origin_of
    route_plans ||--o{ route_stops : sequences
    vehicles ||--o{ route_stops : assigned_to
    shipments ||--o{ route_stops : delivers

    organizations ||--o{ risk_alerts : monitors
    organizations ||--o{ recommendations : suggests
    organizations ||--o{ simulations : runs
    organizations ||--o{ audit_logs : audits
    organizations ||--o{ import_jobs : imports
```

---

## 2. Core Tables & Constraints Summary

### Identity, Auth & Multi-Tenancy (Neon Native)
- **`users`**: `id (UUID PK)`, `email (CITEXT/VARCHAR UNIQUE NOT NULL)`, `password_hash (TEXT NOT NULL)`, `is_verified (BOOLEAN)`, `is_active (BOOLEAN)`, `created_at`, `updated_at`.
- **`refresh_tokens`**: `id (UUID PK)`, `user_id (FK -> users.id)`, `token_hash (TEXT UNIQUE)`, `expires_at`, `revoked_at`, `created_at`.
- **`verification_tokens`**: `id (UUID PK)`, `user_id (FK -> users.id)`, `token_type ('email_verify' | 'password_reset')`, `token_hash (TEXT UNIQUE)`, `expires_at`, `used_at`, `created_at`.
- **`profiles`**: `id (UUID PK, FK -> users.id)`, `full_name`, `avatar_url`, `created_at`, `updated_at`.
- **`organizations`**: `id (UUID PK)`, `name`, `slug (UNIQUE)`, `base_currency (CHAR(3) DEFAULT 'USD')`, `timezone (VARCHAR DEFAULT 'UTC')`, `settings_json (JSONB)`, `created_at`, `updated_at`.
- **`organization_members`**: `id (UUID PK)`, `organization_id (FK)`, `user_id (FK)`, `role ('administrator' | 'supply_chain_manager' | 'warehouse_manager' | 'logistics_manager' | 'data_analyst' | 'demo_viewer')`, `status ('active' | 'invited' | 'suspended')`, `created_at`. `UNIQUE(organization_id, user_id)`.

### Catalog, Suppliers & Warehouses
- **`categories`**: `id`, `organization_id`, `name`, `description`. `UNIQUE(organization_id, name)`.
- **`products`**: `id`, `organization_id`, `category_id`, `sku`, `name`, `description`, `unit_price NUMERIC(12,2)`, `unit_cost NUMERIC(12,2)`, `weight_kg NUMERIC(10,3)`, `volume_m3 NUMERIC(10,4)`, `reorder_level INT CHECK >= 0`, `is_active BOOLEAN`, `created_at`, `updated_at`. `UNIQUE(organization_id, sku)`.
- **`suppliers`**: `id`, `organization_id`, `supplier_code`, `name`, `region`, `expected_lead_time_days INT CHECK > 0`, `status`, `created_at`, `updated_at`. `UNIQUE(organization_id, supplier_code)`.
- **`supplier_products`**: `id`, `organization_id`, `supplier_id`, `product_id`, `procurement_price NUMERIC(12,2)`, `minimum_order_quantity INT CHECK > 0`, `lead_time_days INT CHECK > 0`. `UNIQUE(organization_id, supplier_id, product_id)`.
- **`supplier_performance`**: `id`, `organization_id`, `supplier_id`, `period_start`, `period_end`, `on_time_delivery_rate NUMERIC(5,4) CHECK (0..1)`, `defect_rate NUMERIC(5,4) CHECK (0..1)`, `fulfillment_rate NUMERIC(5,4) CHECK (0..1)`, `lead_time_variance NUMERIC(8,3)`, `reliability_score NUMERIC(5,2) CHECK (0..100)`, `data_source`.
- **`warehouses`**: `id`, `organization_id`, `name`, `warehouse_code`, `city`, `country`, `latitude DOUBLE PRECISION`, `longitude DOUBLE PRECISION`, `location GEOGRAPHY(POINT, 4326)`, `storage_capacity_m3 NUMERIC(12,2) CHECK > 0`, `operating_status`, `created_at`. `UNIQUE(organization_id, warehouse_code)`.

### Inventory, Orders & Procurement
- **`inventory`**: `id`, `organization_id`, `warehouse_id`, `product_id`, `quantity_on_hand INT CHECK >= 0`, `quantity_reserved INT CHECK >= 0`, `updated_at`. `CHECK (quantity_reserved <= quantity_on_hand)`, `UNIQUE(organization_id, warehouse_id, product_id)`.
- **`inventory_movements`**: `id`, `organization_id`, `warehouse_id`, `product_id`, `movement_type ('receipt'|'dispatch'|'transfer_in'|'transfer_out'|'adjustment'|'reservation'|'release'|'return'|'damage')`, `quantity INT`, `reference_type`, `reference_id`, `idempotency_key`, `performed_by`, `created_at`. `UNIQUE(organization_id, idempotency_key)`.
- **`customers`**: `id`, `organization_id`, `customer_code`, `customer_segment`, `city`, `region`, `country`, `latitude`, `longitude`.
- **`orders`**: `id`, `organization_id`, `customer_id`, `warehouse_id`, `order_number`, `order_date`, `promised_delivery_date`, `status`, `total_amount NUMERIC(14,2)`, `currency`, `created_at`, `updated_at`. `UNIQUE(organization_id, order_number)`.
- **`order_items`**: `id`, `organization_id`, `order_id`, `product_id`, `quantity INT CHECK > 0`, `unit_price NUMERIC(12,2)`, `discount NUMERIC(12,2)`, `line_total NUMERIC(14,2)`.
- **`purchase_orders`**: `id`, `organization_id`, `supplier_id`, `warehouse_id`, `purchase_order_number`, `order_date`, `expected_arrival_date`, `status`, `total_cost NUMERIC(14,2)`, `currency`. `UNIQUE(organization_id, purchase_order_number)`.
- **`purchase_order_items`**: `id`, `organization_id`, `purchase_order_id`, `product_id`, `ordered_quantity INT CHECK > 0`, `received_quantity INT CHECK >= 0`, `unit_cost NUMERIC(12,2)`.

### Logistics, ML, Optimization, Risk & Audit
- **`vehicles`**: `id`, `organization_id`, `vehicle_code`, `vehicle_type`, `capacity_kg`, `capacity_m3`, `fuel_efficiency_km_per_litre`, `cost_per_km`, `status`.
- **`shipments`**: `id`, `organization_id`, `order_id`, `warehouse_id`, `tracking_number`, `shipping_mode`, `scheduled_dispatch_date`, `actual_dispatch_date`, `estimated_delivery_date`, `actual_delivery_date`, `shipping_cost NUMERIC(12,2)`, `distance_km NUMERIC(10,2)`, `status`.
- **`shipment_events`**: `id`, `organization_id`, `shipment_id`, `event_type`, `event_timestamp`, `latitude`, `longitude`, `data_source`, `description`.
- **`demand_history`**: `id`, `organization_id`, `product_id`, `warehouse_id (NULLABLE)`, `demand_date`, `observed_quantity NUMERIC(12,2)`, `data_source`.
- **`model_versions`**: `id`, `model_name`, `model_type`, `version`, `dataset_source`, `dataset_hash`, `artifact_path`, `training_date`, `metrics_json (JSONB)`, `feature_schema_json (JSONB)`, `is_active BOOLEAN`.
- **`demand_forecasts`**: `id`, `organization_id`, `product_id`, `warehouse_id (NULLABLE)`, `forecast_date`, `predicted_quantity`, `lower_bound`, `upper_bound`, `model_version_id`, `generated_at`.
- **`shipment_predictions`**: `id`, `organization_id`, `shipment_id`, `model_version_id`, `delay_probability NUMERIC(5,4) CHECK (0..1)`, `risk_level`, `predicted_class SMALLINT CHECK (0..1)`, `explanation_json (JSONB)`, `input_snapshot_json (JSONB)`, `predicted_at`.
- **`route_plans`** & **`route_stops`**: Route optimization outputs with `distance_source` (`osrm_road_graph` | `geodesic_demo_fallback`).
- **`risk_alerts`**: `id`, `organization_id`, `alert_type`, `severity`, `entity_type`, `entity_id`, `title`, `description`, `evidence_json`, `recommendation`, `status`, `deduplication_key`, `assigned_user_id`, `created_at`, `resolved_at`. `UNIQUE(organization_id, deduplication_key)` for open alerts.
- **`recommendations`**, **`simulations`**, **`audit_logs`**, **`import_jobs`**: Full JSONB provenance, approval audit trail, and status tracking.

---

## 3. Indexing Strategy

- Tenant & status: `(organization_id)`, `(organization_id, status)`, `(organization_id, created_at DESC)`
- Time-series & analytics: `(organization_id, order_date DESC)`, `(organization_id, product_id, demand_date)`, `(organization_id, generated_at DESC)`
- Lookups & uniqueness: `(organization_id, sku)`, `(organization_id, warehouse_id, product_id)`, `(organization_id, supplier_id, product_id)`
- Risk & triage: `(organization_id, severity, status)`
- Spatial: `GIST(location)` on `warehouses` for nearest-warehouse PostGIS queries (`ST_Distance`).
