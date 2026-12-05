import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from app.ml.inference.registry import get_artifact_registry


def generate_recursive_forecast(
    *,
    sku: str,
    category: str,
    unit_price: float,
    history_series: list[tuple[date, float]],
    horizon_days: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Produce recursive multi-step observed-sales forecasts with prediction intervals."""
    bundle, meta = get_artifact_registry().get_demand_model()
    pipeline = bundle["pipeline"]
    residual_std = float(bundle.get("residual_std", 5.0))

    if history_series:
        sorted_hist = sorted(history_series, key=lambda x: x[0])
        last_date = sorted_hist[-1][0]
        # Build dense trailing 35-day buffer within the observed active span
        start_buf = last_date - timedelta(days=34)
        hist_map = {d: float(q) for d, q in sorted_hist}
        values: list[float] = []
        cursor = start_buf
        while cursor <= last_date:
            values.append(hist_map.get(cursor, 0.0))
            cursor += timedelta(days=1)
        history_basis = "observed_product_history"
    else:
        last_date = date.today()
        values = [5.0] * 35
        history_basis = "cold_start_prior"

    predictions: list[dict[str, Any]] = []
    for step in range(1, horizon_days + 1):
        target_date = last_date + timedelta(days=step)
        lag_1 = values[-1]
        lag_7 = values[-7] if len(values) >= 7 else lag_1
        lag_14 = values[-14] if len(values) >= 14 else lag_7
        lag_28 = values[-28] if len(values) >= 28 else lag_14
        rm_7 = float(np.mean(values[-7:]))
        rm_14 = float(np.mean(values[-14:]))
        rm_28 = float(np.mean(values[-28:]))
        rstd_7 = float(np.std(values[-7:]))

        row = pd.DataFrame(
            [
                {
                    "sku": sku,
                    "category": category,
                    "day_of_week": target_date.weekday(),
                    "month": target_date.month,
                    "quarter": ((target_date.month - 1) // 3) + 1,
                    "is_weekend": 1 if target_date.weekday() >= 5 else 0,
                    "lag_1": lag_1,
                    "lag_7": lag_7,
                    "lag_14": lag_14,
                    "lag_28": lag_28,
                    "rolling_mean_7": rm_7,
                    "rolling_mean_14": rm_14,
                    "rolling_mean_28": rm_28,
                    "rolling_std_7": rstd_7,
                    "avg_unit_price": unit_price,
                }
            ]
        )
        pred_qty = max(0.0, float(pipeline.predict(row)[0]))
        # Uncertainty widens gently with square root of forecast horizon step
        interval_half = 1.96 * residual_std * math.sqrt(1.0 + (step - 1) * 0.08)
        predictions.append(
            {
                "forecast_date": target_date,
                "predicted_quantity": round(pred_qty, 2),
                "lower_bound": round(max(0.0, pred_qty - interval_half), 2),
                "upper_bound": round(pred_qty + interval_half, 2),
            }
        )
        values.append(pred_qty)

    info = {
        "model_name": meta["model_name"],
        "display_name": meta["display_name"],
        "version": meta["version"],
        "history_basis": history_basis,
        "note": (
            "Forecasts expected observed sales based on origin-shifted lags; "
            "unrecorded stockouts may constrain observed history."
        ),
    }
    return predictions, info
