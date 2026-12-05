# SupplyMesh AI — Model Cards

---

## Model Card 1: Product Demand Forecaster (`demand_forecast_linear_regression`)

### Model Details
- **Model Name / Version**: `demand_forecast_linear_regression` (`v1.0.0`)
- **Algorithm**: Ordinary Least Squares Linear Regression (wrapped in `scikit-learn` `ColumnTransformer` + `OneHotEncoder` + `StandardScaler` pipeline)
- **Training Timestamp**: `2026-12-05T12:51:45+00:00`
- **Artifact**: `backend/app/ml/artifacts/demand_forecast_model.joblib` (`3,196` bytes)
- **Runtime Dependencies**: Python `3.11.9`, `scikit-learn 1.6.1`, `pandas 2.2.3`, `numpy 2.1.3`

### Intended Use & Users
- **Intended Use**: 7-day, 30-day, and 90-day SKU demand forecasting for inventory replenishment planning, EOQ/ROP estimation, and executive supply-demand alignment.
- **Intended Users**: Supply Chain Managers, Warehouse Managers, and Data Analysts.

### Training & Evaluation Data
- **Source**: DataCo SMART Supply Chain top 25 active SKUs daily observed sales (`dataset_hash`: `fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6`).
- **Splits**: Train `17,073` rows | Validation `3,365` rows | Test `1,314` rows (strict chronological split).

### Quantitative Evaluation
- **Validation**: `MAE = 3.9238`, `RMSE = 7.0631`, `WAPE = 0.2691`, `sMAPE = 1.1238`, `R² = 0.9001`
- **Test**: `MAE = 7.6435`, `RMSE = 10.7458`, `WAPE = 0.2232`, `sMAPE = 0.2353`, `R² = 0.7610`
- **Prediction Interval Scale**: `residual_std = 7.0603`

### Limitations & Caveats
1. Forecasts **observed historical sales** rather than unconstrained demand; historical stockouts can censor sales counts.
2. Trained on the top 25 highest-volume SKUs; unseen or sparse SKUs fall back to historical moving-average/price/lag heuristics.
3. Multi-step recursive predictions at 30-day and 90-day horizons accumulate forecast uncertainty over successive steps.

---

## Model Card 2: Pre-Dispatch Shipment Delay Predictor (`delay_classifier_gradient_boosting_classifier`)

### Model Details
- **Model Name / Version**: `delay_classifier_gradient_boosting_classifier` (`v1.0.0`)
- **Algorithm**: `GradientBoostingClassifier` (`scikit-learn 1.6.1`) with `ColumnTransformer` preprocessing
- **Training Timestamp**: `2026-12-05T12:52:39+00:00`
- **Artifact**: `backend/app/ml/artifacts/delay_classifier_model.joblib` (`86,631` bytes)
- **Risk Thresholds**: `low < 0.30` | `medium 0.30–<0.60` | `high 0.60–<0.80` | `critical >= 0.80`

### Intended Use & Users
- **Intended Use**: Score pre-dispatch shipment delay probability *before* carrier handoff so Logistics Managers can switch shipping mode, buffer SLA windows, or re-route before delays occur.
- **Out-of-Scope**: Not intended for automated punitive carrier SLA termination or causal root-cause attribution.

### Training & Evaluation Data
- **Source**: DataCo SMART Supply Chain order-level non-canceled shipments (`dataset_hash`: `fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6`).
- **Splits**: Train `44,027` rows | Validation `9,435` rows | Test `9,435` rows (strict chronological split).
- **Leakage Controls**: Excluded post-dispatch fields (`Days for shipping (real)`, `Delivery Status`, `shipping date (DateOrders)`, `Order Profit Per Order`, `Benefit per order`).

### Quantitative Evaluation
- **Validation**: `Accuracy = 0.6945`, `Precision = 0.8733`, `Recall = 0.5431`, `F1 = 0.6697`, `ROC-AUC = 0.7484`, `PR-AUC = 0.8361`, `Brier = 0.1887`
- **Test**: `Accuracy = 0.6952`, `Precision = 0.8888`, `Recall = 0.5375`, `F1 = 0.6699`, `ROC-AUC = 0.7419`, `PR-AUC = 0.8357`, `Brier = 0.1884`
- **Test Confusion Matrix**: `TN = 3,641`, `FP = 365`, `FN = 2,511`, `TP = 2,918`

### Limitations & Ethical Considerations
1. Feature attributions (SHAP / feature importance) quantify statistical association, not causal mechanisms.
2. Public DataCo records do not include live weather, port strikes, customs holds, or real-time carrier congestion telemetry.
3. Orders marked `Shipping canceled` (`7,754` raw records) were excluded because no delivery realization occurred.
