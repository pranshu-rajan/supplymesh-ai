# Dataset Mapping & Provenance Plan

## 1. Provenance Taxonomy

Every imported, generated, or predicted record uses an explicit `data_source` attribute from the controlled vocabulary:
1. `historical_public` — Cleaned records derived from public benchmark datasets (DataCo, Olist, M5).
2. `synthetic` — Deterministic, seeded (`seed=42`) operational data generated for entities missing from public datasets (warehouses, inventory levels, vehicles, purchase orders, supplier defects).
3. `user_entered` — Operational records created by authenticated users via API/CSV import.
4. `model_predicted` — Outputs produced by registered ML models (`demand_forecasts`, `shipment_predictions`).
5. `simulated` — Non-destructive scenario runs (`simulations`) and explicitly labeled simulated shipment tracking events.

---

## 2. Primary Dataset: DataCo SMART Supply Chain

- **Source**: DataCo SMART Supply Chain for Big Data Analysis (~180,519 rows, 53 columns).
- **Use Cases**: Historical orders, revenue/profit KPIs, observed daily product demand forecasting, and supervised pre-dispatch shipment delay classification.

### Column Mapping & Leakage / PII Filtering
| Raw DataCo Column(s) | Target Entity / Role | Handling / Privacy / Leakage Rule |
| :--- | :--- | :--- |
| `Customer Fname`, `Customer Lname`, `Customer Email`, `Customer Password`, `Customer Street` | **DROPPED** | Stripped immediately during `clean_dataset.py` (PII protection) |
| `Customer Id`, `Customer Segment`, `Customer City`, `Customer State`, `Customer Country`, `Latitude`, `Longitude` | `customers` | Anonymized `customer_code = f"CUST-{Customer Id}"` |
| `Category Id`, `Category Name` | `categories` | Normalized category names |
| `Product Card Id`, `Product Name`, `Product Price`, `Product Category Id` | `products` | Deterministic SKU (`SKU-{Product Card Id}`), `unit_price`, estimated `unit_cost` when missing |
| `Order Id`, `order date (DateOrders)`, `Order Status`, `Order Item Quantity`, `Order Item Discount`, `Order Item Total` | `orders`, `order_items` | Grouped by `Order Id` so order lines never split across train/test sets |
| `Shipping Mode`, `Days for shipment (scheduled)`, `Order Region`, `Order Country`, `Order City` | `shipments` + Delay Classifier **Features** | Valid pre-dispatch features only |
| `Days for shipping (real)`, `Delivery Status`, `Late_delivery_risk` | Delay Classifier **Target / Excluded** | `Late_delivery_risk` (or `real > scheduled`) is target `y`; `Days for shipping (real)` and `Delivery Status` are **strictly excluded** from features |

---

## 3. Secondary Datasets (Isolated Benchmarks)

- **Brazilian E-Commerce by Olist**: Used strictly for standalone delivery-time, freight, and seller-performance experiments in `ml/experiments/`. Never joined with DataCo records.
- **M5 Forecasting**: Used strictly for standalone retail demand forecasting & hierarchical seasonality benchmarks in `ml/experiments/`. Never merged with DataCo SKUs.

---

## 4. Seeded Demo Dataset Budget (Student / Free-Tier Friendly)

To stay well within Neon & Render free-tier storage and memory limits, `scripts/generate_demo_data.py` produces a curated demonstration dataset:
- **150 products** across 8–10 categories
- **5 warehouses** with real-world city coordinates
- **20 suppliers** with `supplier_products` mappings and historical performance periods
- **10 delivery vehicles** with weight/volume capacities and cost/km parameters
- **6,000 historical orders** and corresponding shipments & daily `demand_history` observations (spanning 18–24 months) for forecasting and delay analytics
- **1 isolated Demo Organization** (`demo-org`) accessible via Demo Viewer mode without exposing any private tenant data.
