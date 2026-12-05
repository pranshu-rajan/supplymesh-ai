"""Train and evaluate 10 demand forecasting models on cleaned DataCo observed sales."""

from __future__ import annotations

import json
import sys
import warnings
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")

DEMAND_PATH = Path("data/processed/daily_demand.csv.gz")
MANIFEST_PATH = Path("data/processed/cleaning_manifest.json")
BACKEND_ARTIFACT_DIR = Path("backend/app/ml/artifacts")
ML_ARTIFACT_DIR = Path("ml/artifacts")

FEATURE_COLUMNS = [
    "sku",
    "category",
    "day_of_week",
    "month",
    "quarter",
    "is_weekend",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "rolling_mean_7",
    "rolling_mean_14",
    "rolling_mean_28",
    "rolling_std_7",
    "avg_unit_price",
]


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.maximum(0.0, np.asarray(y_pred, dtype=float))
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    denom = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(y_true - y_pred)) / denom) if denom > 0 else 0.0
    smape_denom = np.abs(y_true) + np.abs(y_pred)
    smape_terms = np.where(smape_denom > 0, 2.0 * np.abs(y_true - y_pred) / smape_denom, 0.0)
    smape = float(np.mean(smape_terms))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) > 1 else 0.0
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape": round(wape, 4),
        "smape": round(smape, 4),
        "r2": round(r2, 4),
    }


def build_lag_features(demand_df: pd.DataFrame, top_n_skus: int = 25) -> pd.DataFrame:
    demand_df = demand_df.copy()
    demand_df["order_date"] = pd.to_datetime(demand_df["order_date"])

    top_ids = (
        demand_df.groupby("Product Card Id")["observed_quantity"]
        .sum()
        .sort_values(ascending=False)
        .head(top_n_skus)
        .index
    )
    sub = demand_df[demand_df["Product Card Id"].isin(top_ids)].copy()

    frames: list[pd.DataFrame] = []
    for pid, grp in sub.groupby("Product Card Id"):
        grp = grp.sort_values("order_date")
        # Only cover the product's active observed window (never fabricate pre-launch demand)
        idx = pd.date_range(grp["order_date"].min(), grp["order_date"].max(), freq="D")
        daily = (
            grp.set_index("order_date")[["observed_quantity", "avg_unit_price"]]
            .reindex(idx)
            .rename_axis("order_date")
            .reset_index()
        )
        daily["observed_quantity"] = daily["observed_quantity"].fillna(0.0)
        daily["avg_unit_price"] = daily["avg_unit_price"].ffill().bfill()
        daily["sku"] = f"SKU-{int(pid)}"
        daily["category"] = str(grp["Category Name"].iloc[0])

        # Strictly origin-shifted features (lag >= 1) to prevent target leakage
        s = daily["observed_quantity"]
        daily["lag_1"] = s.shift(1)
        daily["lag_7"] = s.shift(7)
        daily["lag_14"] = s.shift(14)
        daily["lag_28"] = s.shift(28)
        daily["rolling_mean_7"] = s.shift(1).rolling(7).mean()
        daily["rolling_mean_14"] = s.shift(1).rolling(14).mean()
        daily["rolling_mean_28"] = s.shift(1).rolling(28).mean()
        daily["rolling_std_7"] = s.shift(1).rolling(7).std().fillna(0.0)

        daily["day_of_week"] = daily["order_date"].dt.dayofweek
        daily["month"] = daily["order_date"].dt.month
        daily["quarter"] = daily["order_date"].dt.quarter
        daily["is_weekend"] = (daily["day_of_week"] >= 5).astype(int)

        frames.append(daily.dropna(subset=["lag_28", "rolling_mean_28"]))

    panel = pd.concat(frames, ignore_index=True).sort_values(["order_date", "sku"])
    return panel


def evaluate_aggregate_time_series(demand_df: pd.DataFrame) -> list[dict]:
    """Compare Holt-Winters and SARIMA on the aggregate daily series against Naive."""
    agg = (
        demand_df.assign(order_date=pd.to_datetime(demand_df["order_date"]))
        .groupby("order_date")["observed_quantity"]
        .sum()
        .asfreq("D", fill_value=0.0)
        .sort_index()
    )
    n = len(agg)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)
    train_s = agg.iloc[:train_end]
    val_s = agg.iloc[train_end:val_end]
    test_s = agg.iloc[val_end:]

    results: list[dict] = []

    # Holt-Winters
    try:
        hw = ExponentialSmoothing(
            train_s, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated"
        ).fit(optimized=True)
        val_pred = hw.forecast(len(val_s)).to_numpy()
        hw_full = ExponentialSmoothing(
            pd.concat([train_s, val_s]),
            trend="add",
            seasonal="add",
            seasonal_periods=7,
            initialization_method="estimated",
        ).fit(optimized=True)
        test_pred = hw_full.forecast(len(test_s)).to_numpy()
        results.append(
            {
                "model_name": "Holt-Winters Exponential Smoothing",
                "scope": "aggregate_daily_series",
                "val_metrics": compute_regression_metrics(val_s.to_numpy(), val_pred),
                "test_metrics": compute_regression_metrics(test_s.to_numpy(), test_pred),
            }
        )
    except Exception as exc:
        results.append({"model_name": "Holt-Winters Exponential Smoothing", "error": str(exc)})

    # SARIMA
    try:
        sarima = SARIMAX(
            train_s, order=(1, 1, 1), seasonal_order=(1, 0, 1, 7), enforce_stationarity=False
        ).fit(disp=False)
        val_pred = sarima.forecast(len(val_s)).to_numpy()
        sarima_full = SARIMAX(
            pd.concat([train_s, val_s]),
            order=(1, 1, 1),
            seasonal_order=(1, 0, 1, 7),
            enforce_stationarity=False,
        ).fit(disp=False)
        test_pred = sarima_full.forecast(len(test_s)).to_numpy()
        results.append(
            {
                "model_name": "SARIMA(1,1,1)(1,0,1,7)",
                "scope": "aggregate_daily_series",
                "val_metrics": compute_regression_metrics(val_s.to_numpy(), val_pred),
                "test_metrics": compute_regression_metrics(test_s.to_numpy(), test_pred),
            }
        )
    except Exception as exc:
        results.append({"model_name": "SARIMA(1,1,1)(1,0,1,7)", "error": str(exc)})

    return results


def train_and_evaluate() -> dict:
    demand_df = pd.read_csv(DEMAND_PATH, low_memory=False)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    panel = build_lag_features(demand_df, top_n_skus=25)
    dates = sorted(panel["order_date"].unique())
    train_cutoff = dates[int(len(dates) * 0.70)]
    val_cutoff = dates[int(len(dates) * 0.85)]

    train_df = panel[panel["order_date"] <= train_cutoff].copy()
    val_df = panel[(panel["order_date"] > train_cutoff) & (panel["order_date"] <= val_cutoff)].copy()
    test_df = panel[panel["order_date"] > val_cutoff].copy()

    X_train, y_train = train_df[FEATURE_COLUMNS], train_df["observed_quantity"].to_numpy()
    X_val, y_val = val_df[FEATURE_COLUMNS], val_df["observed_quantity"].to_numpy()
    X_test, y_test = test_df[FEATURE_COLUMNS], test_df["observed_quantity"].to_numpy()

    cat_cols = ["sku", "category"]
    num_cols = [c for c in FEATURE_COLUMNS if c not in cat_cols]

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]),
                num_cols,
            ),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                cat_cols,
            ),
        ]
    )

    comparison_table: list[dict] = []

    # Baselines (1-3)
    baselines = {
        "Naive Baseline (Lag-1)": (X_val["lag_1"].to_numpy(), X_test["lag_1"].to_numpy()),
        "Seasonal Naive (Lag-7)": (X_val["lag_7"].to_numpy(), X_test["lag_7"].to_numpy()),
        "Moving Average (7-day)": (
            X_val["rolling_mean_7"].to_numpy(),
            X_test["rolling_mean_7"].to_numpy(),
        ),
    }
    for name, (vp, tp) in baselines.items():
        comparison_table.append(
            {
                "model_name": name,
                "scope": "product_daily_panel",
                "val_metrics": compute_regression_metrics(y_val, vp),
                "test_metrics": compute_regression_metrics(y_test, tp),
            }
        )

    # Parametric & Tree ML models (4-8)
    candidates = {
        "Linear Regression": LinearRegression(),
        "Ridge Regression": Ridge(alpha=5.0, random_state=42),
        "Random Forest Regressor": RandomForestRegressor(
            n_estimators=100, max_depth=12, min_samples_leaf=3, random_state=42, n_jobs=-1
        ),
        "Gradient Boosting Regressor": GradientBoostingRegressor(
            n_estimators=120, max_depth=4, learning_rate=0.05, random_state=42
        ),
        "XGBoost Regressor": xgb.XGBRegressor(
            n_estimators=150,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            n_jobs=-1,
        ),
    }

    best_name = ""
    best_pipeline: Pipeline | None = None
    best_val_wape = float("inf")
    best_val_metrics: dict = {}
    best_test_metrics: dict = {}
    best_test_preds: np.ndarray = np.array([])

    for name, estimator in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("model", estimator)])
        pipe.fit(X_train, y_train)
        val_pred = np.maximum(0.0, pipe.predict(X_val))
        test_pred = np.maximum(0.0, pipe.predict(X_test))
        val_m = compute_regression_metrics(y_val, val_pred)
        test_m = compute_regression_metrics(y_test, test_pred)
        comparison_table.append(
            {
                "model_name": name,
                "scope": "product_daily_panel",
                "val_metrics": val_m,
                "test_metrics": test_m,
            }
        )
        if val_m["wape"] < best_val_wape:
            best_val_wape = val_m["wape"]
            best_name = name
            best_pipeline = pipe
            best_val_metrics = val_m
            best_test_metrics = test_m
            best_test_preds = test_pred

    # Statistical aggregate series benchmarks (9-10)
    statistical_results = evaluate_aggregate_time_series(demand_df)
    comparison_table.extend(statistical_results)

    assert best_pipeline is not None
    # Refit winning pipeline on train + val? Keep train-only or refit on train+val for production:
    # We record genuine train->val->test metrics above BEFORE refitting for deployment,
    # and compute residual std on validation residuals for genuine 80% / 95% prediction intervals.
    val_residuals = y_val - np.maximum(0.0, best_pipeline.predict(X_val))
    residual_std = float(np.std(val_residuals))

    # Extract feature importances when supported
    model_step = best_pipeline.named_steps["model"]
    prep_step = best_pipeline.named_steps["prep"]
    feature_names = list(prep_step.get_feature_names_out())
    feature_importance: list[dict[str, float | str]] = []
    if hasattr(model_step, "feature_importances_"):
        importances = model_step.feature_importances_
        pairs = sorted(
            zip(feature_names, importances, strict=False), key=lambda x: float(x[1]), reverse=True
        )[:15]
        feature_importance = [
            {"feature": str(f), "importance": round(float(imp), 5)} for f, imp in pairs
        ]
    elif hasattr(model_step, "coef_"):
        coefs = np.abs(model_step.coef_)
        pairs = sorted(
            zip(feature_names, coefs, strict=False), key=lambda x: float(x[1]), reverse=True
        )[:15]
        feature_importance = [
            {"feature": str(f), "importance": round(float(imp), 5)} for f, imp in pairs
        ]

    # Sample actual vs predicted pairs for Model Insights visualization
    sample_idx = np.linspace(0, len(y_test) - 1, min(60, len(y_test)), dtype=int)
    actual_vs_predicted = [
        {
            "date": str(test_df.iloc[i]["order_date"].date()),
            "sku": str(test_df.iloc[i]["sku"]),
            "actual": round(float(y_test[i]), 2),
            "predicted": round(float(best_test_preds[i]), 2),
        }
        for i in sample_idx
    ]

    artifact_bundle = {
        "pipeline": best_pipeline,
        "feature_columns": FEATURE_COLUMNS,
        "residual_std": residual_std,
        "model_name": best_name,
        "version": "1.0.0",
    }

    metadata = {
        "model_name": f"demand_forecast_{best_name.lower().replace(' ', '_')}",
        "display_name": best_name,
        "model_type": "regression_demand_forecasting",
        "version": "1.0.0",
        "training_date": datetime.now(UTC).isoformat(),
        "dataset_source": "DataCo SMART Supply Chain (top 25 active SKUs daily observed sales)",
        "dataset_hash": manifest["raw_sha256"],
        "train_samples": int(len(train_df)),
        "validation_samples": int(len(val_df)),
        "test_samples": int(len(test_df)),
        "residual_std": round(residual_std, 4),
        "validation_metrics": best_val_metrics,
        "test_metrics": best_test_metrics,
        "model_comparison": comparison_table,
        "feature_importance": feature_importance,
        "actual_vs_predicted_sample": actual_vs_predicted,
        "feature_schema": {
            "columns": FEATURE_COLUMNS,
            "horizon_modes": [7, 30, 90],
            "forecast_strategy": "recursive_origin_shifted",
        },
        "dependencies": {
            "python": sys.version.split()[0],
            "scikit_learn": sklearn.__version__,
            "xgboost": xgb.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
        "limitations": [
            "Forecasts observed historical sales from DataCo rather than unconstrained true demand (unrecorded stockouts may censor demand).",
            "Trained on the top 25 highest-volume SKUs; long-tail SKUs with sparse sales fall back to category/price/lag heuristics.",
            "Multi-step horizons (30d, 90d) accumulate recursive prediction uncertainty.",
        ],
    }

    for out_dir in (BACKEND_ARTIFACT_DIR, ML_ARTIFACT_DIR):
        out_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact_bundle, out_dir / "demand_forecast_model.joblib", compress=3)
        (out_dir / "demand_forecast_metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )

    print(f"Selected Demand Model: {best_name} (Val WAPE={best_val_metrics['wape']}, Test WAPE={best_test_metrics['wape']})")
    print(f"Test MAE={best_test_metrics['mae']}, RMSE={best_test_metrics['rmse']}, R2={best_test_metrics['r2']}")
    return metadata


if __name__ == "__main__":
    train_and_evaluate()
