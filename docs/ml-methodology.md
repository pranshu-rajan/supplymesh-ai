# SupplyMesh AI — Machine Learning Methodology

This document describes the end-to-end offline training, validation, leakage-prevention, and online inference architecture for SupplyMesh AI's two production machine learning pipelines.

---

## 1. Source Dataset & Audit

- **Raw Dataset**: DataCo SMART Supply Chain (`data/raw/DataCoSupplyChainDataset.csv`, 180,519 raw rows × 53 columns) + field schema (`data/raw/DescriptionDataCoSupplyChain.csv`).
- **SHA-256 Clean Snapshot**: `fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6`
- **Cleaning & PII Removal** (`scripts/clean_dataset.py`):
  - Removed personal identifiable / non-analytical columns: `Customer Fname`, `Customer Lname`, `Customer Email`, `Customer Password`, `Customer Street`, `Product Image`, `Product Description` (100% missing in raw CSV).
  - Parsed `order date (DateOrders)` and `shipping date (DateOrders)`.
  - Built an order-level delay table excluding `Shipping canceled` orders (7,754 rows in raw CSV with `Late_delivery_risk = 0` that never had a realized delivery outcome) and built a product-daily sales panel (21,787 rows across top SKUs).

---

## 2. Pipeline A: Product Demand Forecasting (`ml/training/train_demand_forecast.py`)

### 2.1 Problem Formulation
- Forecasts future **daily observed sales units** at **7-day, 30-day, and 90-day** horizons (`recursive_origin_shifted`).
- Explicitly discloses that DataCo records observed historical sales rather than unconstrained demand (stockouts may censor historical sales).

### 2.2 Leakage Prevention & Chronological Split
- Strict chronological split with origin-shifted recursive lag calculation (no future dates or post-target summaries in lag/rolling computations):
  - **Train**: 17,073 samples
  - **Validation**: 3,365 samples
  - **Test**: 1,314 samples
- **Feature Schema** (`15` input features):
  - Categorical: `sku`, `category`
  - Calendar: `day_of_week`, `month`, `quarter`, `is_weekend`
  - Autoregressive lags & rolling statistics: `lag_1`, `lag_7`, `lag_14`, `lag_28`, `rolling_mean_7`, `rolling_mean_14`, `rolling_mean_28`, `rolling_std_7`, `avg_unit_price`

### 2.3 Candidate Model Benchmark (Real DataCo Evaluation)
| Model | Scope | Val WAPE | Val RMSE | Val R² | Test MAE | Test RMSE | Test WAPE | Test R² |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive Baseline (Lag-1) | `product_daily_panel` | 0.3568 | 9.8166 | 0.8070 | 10.9924 | 15.5794 | 0.3209 | 0.4976 |
| Seasonal Naive (Lag-7) | `product_daily_panel` | 0.3615 | 10.0274 | 0.7987 | 10.5883 | 14.7612 | 0.3091 | 0.5490 |
| Moving Average (7-day) | `product_daily_panel` | 0.2826 | 7.5214 | 0.8867 | 8.0819 | 11.3764 | 0.2360 | 0.7321 |
| **Linear Regression (Selected)** | `product_daily_panel` | **0.2691** | **7.0631** | **0.9001** | 7.6435 | 10.7458 | 0.2232 | 0.7610 |
| Ridge Regression | `product_daily_panel` | 0.2695 | 7.0877 | 0.8994 | **7.6250** | **10.7335** | **0.2226** | **0.7615** |
| Gradient Boosting Regressor | `product_daily_panel` | 0.2763 | 7.2444 | 0.8949 | 7.7215 | 10.8775 | 0.2254 | 0.7551 |
| XGBoost Regressor | `product_daily_panel` | 0.2764 | 7.2422 | 0.8950 | 7.7643 | 10.9332 | 0.2267 | 0.7526 |
| Random Forest Regressor | `product_daily_panel` | 0.2769 | 7.2152 | 0.8958 | 7.7937 | 11.0180 | 0.2275 | 0.7487 |
| Holt-Winters Exponential Smoothing | `aggregate_daily_series` | 0.0985 | 42.0548 | -0.2505 | 201.2137 | 229.3213 | 1.4142 | -2.5009 |
| SARIMA(1,1,1)(1,0,1,7) | `aggregate_daily_series` | 0.0987 | 41.9278 | -0.2430 | 203.8396 | 232.3334 | 1.4327 | -2.5935 |

- **Selected Model**: `Linear Regression` (lowest validation WAPE `0.2691`, outperforming all baselines and tree ensembles on validation while generalizing cleanly to test WAPE `0.2232` and $R^2 = 0.7610$; `residual_std = 7.0603` used for 95% prediction interval bounds).
- **Fallback**: Unseen / sparse-history SKUs cleanly fall back to organization demand history heuristics without failing inference.

---

## 3. Pipeline B: Pre-Dispatch Shipment Delay Classifier (`ml/training/train_delay_classifier.py`)

### 3.1 Problem Formulation
- Predicts pre-dispatch binary probability `Late_delivery_risk` $\in [0, 1]$ and maps to operational risk bands:
  - `low`: $< 0.30$
  - `medium`: $0.30 \le p < 0.60$
  - `high`: $0.60 \le p < 0.80$
  - `critical`: $\ge 0.80$

### 3.2 Strict Post-Outcome Leakage Removal
- Explicitly excludes columns realized **after** shipment leaves the warehouse:
  - `Days for shipping (real)`
  - `Delivery Status`
  - `shipping date (DateOrders)`
  - `Order Profit Per Order`
  - `Benefit per order`
- **Chronological Split**:
  - **Train**: 44,027 samples
  - **Validation**: 9,435 samples
  - **Test**: 9,435 samples
- **Pre-Dispatch Features (`13` columns)**: `shipping_mode`, `scheduled_shipping_days`, `category_name`, `customer_segment`, `order_region`, `market`, `order_month`, `order_dayofweek`, `is_weekend`, `order_quantity`, `order_value`, and expanding past-only target-encoded rates `hist_region_delay_rate`, `hist_mode_delay_rate`.

### 3.3 Candidate Classifier Benchmark (Real DataCo Evaluation)
| Model | Val ROC-AUC | Val F1 | Val Brier | Test Accuracy | Test Precision | Test Recall | Test F1 | Test ROC-AUC | Test PR-AUC | Test Brier |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dummy Classifier | 0.5000 | 0.7263 | 0.4298 | 0.5754 | 0.5754 | 1.0000 | 0.7305 | 0.5000 | 0.5754 | 0.4246 |
| **Gradient Boosting Classifier (Selected)** | **0.7484** | 0.6697 | **0.1887** | 0.6952 | 0.8888 | 0.5375 | 0.6699 | 0.7419 | 0.8357 | 0.1884 |
| XGBoost Classifier | 0.7471 | 0.6729 | 0.1888 | 0.6957 | 0.8798 | 0.5458 | 0.6736 | 0.7404 | 0.8358 | 0.1889 |
| Random Forest Classifier | 0.7464 | 0.6741 | 0.1888 | 0.6953 | 0.8851 | 0.5406 | 0.6712 | 0.7469 | 0.8380 | 0.1882 |
| Linear SVM (Calibrated) | 0.7418 | 0.6766 | 0.1899 | 0.6953 | 0.8684 | 0.5544 | 0.6768 | 0.7472 | 0.8380 | 0.1889 |
| Logistic Regression | 0.7415 | 0.6704 | 0.1889 | 0.6948 | 0.8859 | 0.5390 | 0.6702 | **0.7481** | **0.8384** | **0.1880** |
| Gaussian Naive Bayes | 0.7406 | 0.5530 | 0.3197 | 0.6376 | 0.9181 | 0.4065 | 0.5635 | 0.7447 | 0.8360 | 0.3174 |
| K-Nearest Neighbors | 0.7415 | 0.6914 | 0.1987 | 0.6718 | 0.7405 | 0.6613 | 0.6986 | 0.7371 | 0.8165 | 0.1999 |
| Decision Tree Classifier | 0.7381 | 0.6827 | 0.1903 | 0.6940 | 0.8727 | 0.5482 | 0.6734 | 0.7293 | 0.7999 | 0.1910 |

- **Selected Model**: `Gradient Boosting Classifier` (highest validation ROC-AUC `0.7484` and lowest validation Brier score `0.1887`).
- **Test Confusion Matrix (Gradient Boosting Classifier)**: `TN = 3641`, `FP = 365`, `FN = 2511`, `TP = 2918`.
- **Top Feature Attributions**: `hist_mode_delay_rate`, `shipping_mode = First Class`, `shipping_mode = Standard Class`, `scheduled_shipping_days`, `order_value`, `order_region = Southern Europe`, `order_quantity`, `hist_region_delay_rate`.

---

## 4. Production Deployment Architecture

- Training runs strictly **offline** via `ml/training/train_demand_forecast.py` and `ml/training/train_delay_classifier.py`.
- Lightweight serialized pipelines (`demand_forecast_model.joblib`, `3,196` bytes; `delay_classifier_model.joblib`, `86,631` bytes) and `*_metadata.json` are bundled in `backend/app/ml/artifacts/` and loaded lazily once per worker on FastAPI startup (`/ready` verifies artifact compatibility).
