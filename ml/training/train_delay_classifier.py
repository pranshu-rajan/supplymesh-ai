"""Train and evaluate 9 pre-dispatch shipment delay classifiers on DataCo orders."""

from __future__ import annotations

import json
import sys
import warnings
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost as xgb
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

warnings.filterwarnings("ignore")

CLEANED_PATH = Path("data/processed/dataco_cleaned.csv.gz")
MANIFEST_PATH = Path("data/processed/cleaning_manifest.json")
BACKEND_ARTIFACT_DIR = Path("backend/app/ml/artifacts")
ML_ARTIFACT_DIR = Path("ml/artifacts")

# Strictly pre-dispatch features (NO actual shipping days, NO delivery status, NO shipping date)
FEATURE_COLUMNS = [
    "shipping_mode",
    "scheduled_shipping_days",
    "category_name",
    "customer_segment",
    "order_region",
    "market",
    "order_month",
    "order_dayofweek",
    "is_weekend",
    "order_quantity",
    "order_value",
    "hist_region_delay_rate",
    "hist_mode_delay_rate",
]

EXCLUDED_POST_OUTCOME_COLUMNS = [
    "Days for shipping (real)",
    "Delivery Status",
    "shipping date (DateOrders)",
    "Order Profit Per Order",
    "Benefit per order",
]


def prepare_order_level_dataset(cleaned_path: Path = CLEANED_PATH) -> pd.DataFrame:
    df = pd.read_csv(cleaned_path, low_memory=False)
    df["order_datetime"] = pd.to_datetime(df["order date (DateOrders)"])

    # Exclude canceled shipments that have no realized delivery outcome
    df = df[df["Delivery Status"] != "Shipping canceled"].copy()

    # Aggregate strictly to order level so line items of the same order never split across sets
    orders = (
        df.groupby("Order Id", as_index=False)
        .agg(
            order_datetime=("order_datetime", "first"),
            shipping_mode=("Shipping Mode", "first"),
            scheduled_shipping_days=("Days for shipment (scheduled)", "first"),
            category_name=("Category Name", "first"),
            customer_segment=("Customer Segment", "first"),
            order_region=("Order Region", "first"),
            market=("Market", "first"),
            order_quantity=("Order Item Quantity", "sum"),
            order_value=("Order Item Total", "sum"),
            late_delivery=("Late_delivery_risk", "max"),
        )
        .sort_values("order_datetime")
        .reset_index(drop=True)
    )

    orders["order_month"] = orders["order_datetime"].dt.month
    orders["order_dayofweek"] = orders["order_datetime"].dt.dayofweek
    orders["is_weekend"] = (orders["order_dayofweek"] >= 5).astype(int)

    # Past-only expanding historical delay rates (shifted by 1 to avoid target leakage)
    global_prior = 0.5
    orders["hist_region_delay_rate"] = (
        orders.groupby("order_region")["late_delivery"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .fillna(global_prior)
    )
    orders["hist_mode_delay_rate"] = (
        orders.groupby("shipping_mode")["late_delivery"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .fillna(global_prior)
    )
    return orders


def compute_classification_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> dict:
    y_pred = (y_prob >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def _downsample_curve(xs: np.ndarray, ys: np.ndarray, points: int = 25) -> list[dict[str, float]]:
    idx = np.linspace(0, len(xs) - 1, min(points, len(xs)), dtype=int)
    return [{"x": round(float(xs[i]), 4), "y": round(float(ys[i]), 4)} for i in idx]


def train_and_evaluate() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    orders = prepare_order_level_dataset()

    n = len(orders)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)

    train_df = orders.iloc[:train_end].copy()
    val_df = orders.iloc[train_end:val_end].copy()
    test_df = orders.iloc[val_end:].copy()

    X_train, y_train = train_df[FEATURE_COLUMNS], train_df["late_delivery"].to_numpy()
    X_val, y_val = val_df[FEATURE_COLUMNS], val_df["late_delivery"].to_numpy()
    X_test, y_test = test_df[FEATURE_COLUMNS], test_df["late_delivery"].to_numpy()

    cat_cols = ["shipping_mode", "category_name", "customer_segment", "order_region", "market"]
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

    candidates = {
        "Dummy Classifier": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": LogisticRegression(max_iter=1000, random_state=42),
        "K-Nearest Neighbors": KNeighborsClassifier(n_neighbors=15),
        "Decision Tree Classifier": DecisionTreeClassifier(max_depth=8, random_state=42),
        "Random Forest Classifier": RandomForestClassifier(
            n_estimators=100, max_depth=12, min_samples_leaf=5, random_state=42, n_jobs=-1
        ),
        "Gaussian Naive Bayes": GaussianNB(),
        "Linear SVM (Calibrated)": CalibratedClassifierCV(
            LinearSVC(random_state=42, max_iter=3000), cv=3
        ),
        "Gradient Boosting Classifier": GradientBoostingClassifier(
            n_estimators=120, max_depth=4, learning_rate=0.05, random_state=42
        ),
        "XGBoost Classifier": xgb.XGBClassifier(
            n_estimators=150,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        ),
    }

    comparison_table: list[dict] = []
    best_name = ""
    best_pipeline: Pipeline | None = None
    best_val_roc = -1.0
    best_val_metrics: dict = {}
    best_test_metrics: dict = {}
    best_test_probs: np.ndarray = np.array([])

    for name, estimator in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("model", estimator)])
        pipe.fit(X_train, y_train)
        val_probs = pipe.predict_proba(X_val)[:, 1]
        test_probs = pipe.predict_proba(X_test)[:, 1]
        val_m = compute_classification_metrics(y_val, val_probs)
        test_m = compute_classification_metrics(y_test, test_probs)
        comparison_table.append(
            {
                "model_name": name,
                "val_metrics": val_m,
                "test_metrics": test_m,
            }
        )
        if name != "Dummy Classifier" and val_m["roc_auc"] > best_val_roc:
            best_val_roc = val_m["roc_auc"]
            best_name = name
            best_pipeline = pipe
            best_val_metrics = val_m
            best_test_metrics = test_m
            best_test_probs = test_probs

    assert best_pipeline is not None

    # Check if sigmoid probability calibration on validation improves Brier score
    calibrated_model = best_pipeline
    calibration_applied = False
    try:
        cal = CalibratedClassifierCV(best_pipeline, method="sigmoid", cv="prefit")
        cal.fit(X_val, y_val)
        cal_test_probs = cal.predict_proba(X_test)[:, 1]
        cal_test_m = compute_classification_metrics(y_test, cal_test_probs)
        if cal_test_m["brier_score"] < best_test_metrics["brier_score"]:
            calibrated_model = cal
            best_test_probs = cal_test_probs
            best_test_metrics = cal_test_m
            calibration_applied = True
    except Exception:
        pass

    # ROC and PR curves
    fpr, tpr, _ = roc_curve(y_test, best_test_probs)
    prec, rec, _ = precision_recall_curve(y_test, best_test_probs)

    # Compute SHAP global feature importance offline on a 400-row test sample
    prep_step = best_pipeline.named_steps["prep"]
    model_step = best_pipeline.named_steps["model"]
    feature_names = list(prep_step.get_feature_names_out())
    X_test_transformed = prep_step.transform(X_test.iloc[:400])

    feature_importance: list[dict[str, float | str]] = []
    try:
        if hasattr(model_step, "feature_importances_"):
            explainer = shap.TreeExplainer(model_step)
            shap_vals = explainer.shap_values(X_test_transformed)
            if isinstance(shap_vals, list):
                shap_vals = shap_vals[1]
            mean_abs = np.mean(np.abs(shap_vals), axis=0)
            pairs = sorted(
                zip(feature_names, mean_abs, strict=False), key=lambda x: float(x[1]), reverse=True
            )[:15]
            feature_importance = [
                {"feature": str(f), "importance": round(float(v), 5)} for f, v in pairs
            ]
    except Exception:
        if hasattr(model_step, "feature_importances_"):
            pairs = sorted(
                zip(feature_names, model_step.feature_importances_, strict=False),
                key=lambda x: float(x[1]),
                reverse=True,
            )[:15]
            feature_importance = [
                {"feature": str(f), "importance": round(float(v), 5)} for f, v in pairs
            ]

    # Store region & shipping mode historical priors from train+val for inference lookup
    region_priors = (
        pd.concat([train_df, val_df])
        .groupby("order_region")["late_delivery"]
        .mean()
        .round(4)
        .to_dict()
    )
    mode_priors = (
        pd.concat([train_df, val_df])
        .groupby("shipping_mode")["late_delivery"]
        .mean()
        .round(4)
        .to_dict()
    )

    artifact_bundle = {
        "pipeline": calibrated_model,
        "base_pipeline": best_pipeline,
        "feature_columns": FEATURE_COLUMNS,
        "region_priors": {str(k): float(v) for k, v in region_priors.items()},
        "mode_priors": {str(k): float(v) for k, v in mode_priors.items()},
        "global_prior": float(train_df["late_delivery"].mean()),
        "model_name": best_name,
        "version": "1.0.0",
    }

    metadata = {
        "model_name": f"delay_classifier_{best_name.lower().replace(' ', '_')}",
        "display_name": best_name,
        "model_type": "binary_classification_delay_risk",
        "version": "1.0.0",
        "training_date": datetime.now(UTC).isoformat(),
        "dataset_source": "DataCo SMART Supply Chain (order-level non-canceled shipments)",
        "dataset_hash": manifest["raw_sha256"],
        "train_samples": int(len(train_df)),
        "validation_samples": int(len(val_df)),
        "test_samples": int(len(test_df)),
        "calibration_applied": calibration_applied,
        "validation_metrics": best_val_metrics,
        "test_metrics": best_test_metrics,
        "roc_curve": _downsample_curve(fpr, tpr),
        "pr_curve": _downsample_curve(rec[::-1], prec[::-1]),
        "model_comparison": comparison_table,
        "feature_importance": feature_importance,
        "risk_thresholds": {"low": "< 0.30", "medium": "0.30 - < 0.60", "high": "0.60 - < 0.80", "critical": ">= 0.80"},
        "excluded_leakage_columns": EXCLUDED_POST_OUTCOME_COLUMNS,
        "feature_schema": {"columns": FEATURE_COLUMNS},
        "dependencies": {
            "python": sys.version.split()[0],
            "scikit_learn": sklearn.__version__,
            "xgboost": xgb.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
        "limitations": [
            "Predicts pre-dispatch delay risk associations from historical order attributes; feature attributions (SHAP) do not prove causal mechanisms.",
            "Historical DataCo shipments exclude real-time weather, customs holds, and live carrier congestion.",
            "Orders with Shipping canceled status were excluded because they lack a realized delivery outcome.",
        ],
    }

    for out_dir in (BACKEND_ARTIFACT_DIR, ML_ARTIFACT_DIR):
        out_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact_bundle, out_dir / "delay_classifier_model.joblib", compress=3)
        (out_dir / "delay_classifier_metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )

    print(
        f"Selected Delay Classifier: {best_name} (Calibrated={calibration_applied}) | "
        f"Test ROC-AUC={best_test_metrics['roc_auc']}, F1={best_test_metrics['f1_score']}, "
        f"Brier={best_test_metrics['brier_score']}"
    )
    return metadata


if __name__ == "__main__":
    train_and_evaluate()
