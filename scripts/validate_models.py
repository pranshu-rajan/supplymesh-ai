"""Validate serialized ML artifacts, metadata manifests, and sample inference."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd

ARTIFACT_DIR = Path("backend/app/ml/artifacts")


def validate_artifacts(artifact_dir: Path = ARTIFACT_DIR) -> None:
    demand_model_path = artifact_dir / "demand_forecast_model.joblib"
    demand_meta_path = artifact_dir / "demand_forecast_metadata.json"
    delay_model_path = artifact_dir / "delay_classifier_model.joblib"
    delay_meta_path = artifact_dir / "delay_classifier_metadata.json"

    for p in (demand_model_path, demand_meta_path, delay_model_path, delay_meta_path):
        if not p.exists():
            raise FileNotFoundError(f"Missing required ML artifact: {p}")

    demand_bundle = joblib.load(demand_model_path)
    demand_meta = json.loads(demand_meta_path.read_text(encoding="utf-8"))
    sample_demand = pd.DataFrame(
        [
            {
                "sku": "SKU-365",
                "category": "Cleats",
                "day_of_week": 2,
                "month": 11,
                "quarter": 4,
                "is_weekend": 0,
                "lag_1": 12.0,
                "lag_7": 14.0,
                "lag_14": 11.0,
                "lag_28": 10.0,
                "rolling_mean_7": 12.5,
                "rolling_mean_14": 11.8,
                "rolling_mean_28": 11.2,
                "rolling_std_7": 2.1,
                "avg_unit_price": 59.99,
            }
        ]
    )
    demand_pred = demand_bundle["pipeline"].predict(sample_demand)
    assert len(demand_pred) == 1
    assert demand_meta["dataset_hash"]

    delay_bundle = joblib.load(delay_model_path)
    delay_meta = json.loads(delay_meta_path.read_text(encoding="utf-8"))
    sample_delay = pd.DataFrame(
        [
            {
                "shipping_mode": "Second Class",
                "scheduled_shipping_days": 2,
                "category_name": "Cleats",
                "customer_segment": "Consumer",
                "order_region": "Western Europe",
                "market": "Europe",
                "order_month": 11,
                "order_dayofweek": 2,
                "is_weekend": 0,
                "order_quantity": 3,
                "order_value": 179.97,
                "hist_region_delay_rate": 0.55,
                "hist_mode_delay_rate": 0.75,
            }
        ]
    )
    delay_prob = delay_bundle["pipeline"].predict_proba(sample_delay)[:, 1]
    assert 0.0 <= float(delay_prob[0]) <= 1.0
    assert delay_meta["dataset_hash"]

    print(
        f"Validated artifacts successfully: "
        f"demand={demand_meta['display_name']} (pred={float(demand_pred[0]):.2f}), "
        f"delay={delay_meta['display_name']} (prob={float(delay_prob[0]):.4f})"
    )


if __name__ == "__main__":
    validate_artifacts()
