from datetime import UTC, datetime
from typing import Any

import pandas as pd

from app.ml.inference.registry import get_artifact_registry


def classify_risk_level(
    probability: float,
    *,
    medium_threshold: float = 0.30,
    high_threshold: float = 0.60,
    critical_threshold: float = 0.80,
) -> str:
    if probability >= critical_threshold:
        return "critical"
    if probability >= high_threshold:
        return "high"
    if probability >= medium_threshold:
        return "medium"
    return "low"


def build_mitigation_actions(
    *,
    risk_level: str,
    shipping_mode: str,
    scheduled_days: int,
    order_region: str,
    region_delay_rate: float,
) -> list[str]:
    actions: list[str] = []
    if risk_level in {"high", "critical"}:
        if shipping_mode in {"Standard Class", "Second Class"}:
            actions.append(
                f"Evaluate upgrading from {shipping_mode} to First Class or Same Day "
                "if margin allows."
            )
        if scheduled_days <= 2:
            actions.append(
                "Scheduled transit window is tight; prioritize warehouse picking and "
                "early carrier handoff."
            )
        if region_delay_rate >= 0.55:
            actions.append(
                f"Destination region ({order_region}) shows elevated historical delay rates "
                f"({region_delay_rate:.0%}); allocate from a closer hub if stocked."
            )
        actions.append(
            "Notify customer proactively with conservative delivery window expectations."
        )
    elif risk_level == "medium":
        actions.append("Monitor carrier scan milestones at dispatch and confirm buffer inventory.")
    else:
        actions.append("Proceed with standard fulfillment workflow.")
    return actions


def predict_shipment_delay(
    *,
    shipping_mode: str,
    scheduled_shipping_days: int,
    category_name: str,
    customer_segment: str,
    order_region: str,
    market: str,
    order_date: datetime,
    order_quantity: int,
    order_value: float,
    thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    bundle, meta = get_artifact_registry().get_delay_model()
    pipeline = bundle["pipeline"]
    region_priors: dict[str, float] = bundle.get("region_priors", {})
    mode_priors: dict[str, float] = bundle.get("mode_priors", {})
    global_prior = float(bundle.get("global_prior", 0.54))

    hist_region_rate = float(region_priors.get(order_region, global_prior))
    hist_mode_rate = float(mode_priors.get(shipping_mode, global_prior))

    row = pd.DataFrame(
        [
            {
                "shipping_mode": shipping_mode,
                "scheduled_shipping_days": scheduled_shipping_days,
                "category_name": category_name,
                "customer_segment": customer_segment,
                "order_region": order_region,
                "market": market,
                "order_month": order_date.month,
                "order_dayofweek": order_date.weekday(),
                "is_weekend": 1 if order_date.weekday() >= 5 else 0,
                "order_quantity": order_quantity,
                "order_value": order_value,
                "hist_region_delay_rate": hist_region_rate,
                "hist_mode_delay_rate": hist_mode_rate,
            }
        ]
    )

    prob = float(pipeline.predict_proba(row)[0, 1])
    prob = round(min(1.0, max(0.0, prob)), 4)
    predicted_class = 1 if prob >= 0.5 else 0
    th = thresholds or {}
    risk_level = classify_risk_level(
        prob,
        medium_threshold=float(th.get("medium", 0.30)),
        high_threshold=float(th.get("high", 0.60)),
        critical_threshold=float(th.get("critical", 0.80)),
    )

    # Top contributing factors: combine instance values with global model feature importances
    top_factors = [
        {
            "factor": "Shipping Mode Historical Delay Rate",
            "value": f"{shipping_mode} ({hist_mode_rate:.1%})",
            "direction": "increases_risk" if hist_mode_rate >= global_prior else "reduces_risk",
        },
        {
            "factor": "Scheduled Shipping Window",
            "value": f"{scheduled_shipping_days} day(s)",
            "direction": "increases_risk" if scheduled_shipping_days <= 3 else "reduces_risk",
        },
        {
            "factor": "Destination Region Delay Baseline",
            "value": f"{order_region} ({hist_region_rate:.1%})",
            "direction": "increases_risk" if hist_region_rate >= global_prior else "reduces_risk",
        },
    ]
    global_imps = meta.get("feature_importance", [])[:5]
    if isinstance(global_imps, list) and global_imps:
        # Include top model features for transparency
        for imp in global_imps[:2]:
            top_factors.append(
                {
                    "factor": str(imp.get("feature", "")).replace("num__", "").replace("cat__", ""),
                    "value": f"importance={imp.get('importance', 0)}",
                    "direction": "model_driver",
                }
            )

    mitigations = build_mitigation_actions(
        risk_level=risk_level,
        shipping_mode=shipping_mode,
        scheduled_days=scheduled_shipping_days,
        order_region=order_region,
        region_delay_rate=hist_region_rate,
    )

    return {
        "predicted_class": predicted_class,
        "delay_probability": prob,
        "risk_level": risk_level,
        "top_contributing_factors": top_factors,
        "recommended_mitigations": mitigations,
        "model_name": meta["model_name"],
        "model_display_name": meta["display_name"],
        "model_version": meta["version"],
        "predicted_at": datetime.now(UTC),
        "input_snapshot": {
            "shipping_mode": shipping_mode,
            "scheduled_shipping_days": scheduled_shipping_days,
            "category_name": category_name,
            "customer_segment": customer_segment,
            "order_region": order_region,
            "market": market,
            "order_quantity": order_quantity,
            "order_value": order_value,
            "hist_region_delay_rate": hist_region_rate,
            "hist_mode_delay_rate": hist_mode_rate,
        },
        "explanation_disclaimer": (
            "Feature attributions reflect statistical associations learned from historical "
            "DataCo orders and do not prove causal relationships."
        ),
    }
