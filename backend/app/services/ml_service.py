import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.inference.delay_predictor import predict_shipment_delay
from app.ml.inference.demand_forecaster import generate_recursive_forecast
from app.ml.inference.registry import get_artifact_registry
from app.models.catalog import Category, Customer, Product
from app.models.intelligence import (
    DemandForecast,
    DemandHistory,
    ModelVersion,
    ShipmentPrediction,
)
from app.models.operations import Order, OrderItem, Shipment
from app.schemas.ml import (
    DelayPredictRequest,
    DelayPredictResponse,
    ForecastPointOut,
    ForecastPredictRequest,
    ForecastPredictResponse,
    ModelSummaryOut,
)


class MLService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _ensure_model_version_row(
        self, meta: dict[str, Any], artifact_filename: str
    ) -> ModelVersion:
        mv = self.db.execute(
            select(ModelVersion).where(
                ModelVersion.model_name == meta["model_name"],
                ModelVersion.version == meta["version"],
            )
        ).scalar_one_or_none()
        if mv is not None:
            return mv
        mv = ModelVersion(
            model_name=meta["model_name"],
            model_type=meta["model_type"],
            version=meta["version"],
            dataset_source=meta["dataset_source"],
            dataset_hash=meta["dataset_hash"],
            artifact_path=str(Path(get_settings().model_artifact_dir) / artifact_filename),
            training_date=datetime.fromisoformat(meta["training_date"]),
            metrics_json={
                "display_name": meta["display_name"],
                "validation_metrics": meta["validation_metrics"],
                "test_metrics": meta["test_metrics"],
            },
            feature_schema_json=meta["feature_schema"],
            is_active=True,
        )
        self.db.add(mv)
        self.db.flush()
        return mv

    def predict_demand(
        self, organization_id: uuid.UUID, payload: ForecastPredictRequest
    ) -> ForecastPredictResponse:
        product = self.db.execute(
            select(Product).where(
                Product.organization_id == organization_id, Product.id == payload.product_id
            )
        ).scalar_one_or_none()
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        cat_name = "General"
        if product.category_id:
            cat = self.db.execute(
                select(Category).where(Category.id == product.category_id)
            ).scalar_one_or_none()
            if cat:
                cat_name = cat.name

        hist_stmt = select(DemandHistory.demand_date, DemandHistory.observed_quantity).where(
            DemandHistory.organization_id == organization_id,
            DemandHistory.product_id == product.id,
        )
        if payload.warehouse_id is not None:
            hist_stmt = hist_stmt.where(DemandHistory.warehouse_id == payload.warehouse_id)
        hist_rows = self.db.execute(hist_stmt.order_by(DemandHistory.demand_date.asc())).all()
        series = [(d, float(q)) for d, q in hist_rows]

        preds, info = generate_recursive_forecast(
            sku=product.sku,
            category=cat_name,
            unit_price=float(product.unit_price),
            history_series=series,
            horizon_days=payload.horizon_days,
        )

        _, meta = get_artifact_registry().get_demand_model()
        mv = self._ensure_model_version_row(meta, "demand_forecast_model.joblib")
        now = datetime.now(UTC)
        for p in preds:
            self.db.add(
                DemandForecast(
                    organization_id=organization_id,
                    product_id=product.id,
                    warehouse_id=payload.warehouse_id,
                    forecast_date=p["forecast_date"],
                    predicted_quantity=Decimal(str(p["predicted_quantity"])),
                    lower_bound=Decimal(str(p["lower_bound"])),
                    upper_bound=Decimal(str(p["upper_bound"])),
                    model_version_id=mv.id,
                    generated_at=now,
                )
            )
        self.db.commit()

        return ForecastPredictResponse(
            product_id=product.id,
            sku=product.sku,
            product_name=product.name,
            horizon_days=payload.horizon_days,
            model_name=info["display_name"],
            model_version=info["version"],
            history_basis=info["history_basis"],
            note=info["note"],
            history=[
                {"date": d.isoformat(), "observed_quantity": round(q, 2)} for d, q in series[-60:]
            ],
            forecasts=[ForecastPointOut(**p) for p in preds],
        )

    def get_product_forecast_view(
        self, organization_id: uuid.UUID, product_id: uuid.UUID
    ) -> dict[str, Any]:
        product = self.db.execute(
            select(Product).where(
                Product.organization_id == organization_id, Product.id == product_id
            )
        ).scalar_one_or_none()
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        hist = self.db.execute(
            select(DemandHistory.demand_date, DemandHistory.observed_quantity)
            .where(
                DemandHistory.organization_id == organization_id,
                DemandHistory.product_id == product.id,
            )
            .order_by(DemandHistory.demand_date.asc())
        ).all()
        forecasts = self.db.execute(
            select(DemandForecast)
            .where(
                DemandForecast.organization_id == organization_id,
                DemandForecast.product_id == product.id,
            )
            .order_by(DemandForecast.generated_at.desc(), DemandForecast.forecast_date.asc())
            .limit(90)
        ).scalars().all()
        return {
            "product_id": str(product.id),
            "sku": product.sku,
            "product_name": product.name,
            "history": [
                {"date": d.isoformat(), "observed_quantity": float(q)} for d, q in hist[-60:]
            ],
            "forecasts": [
                {
                    "forecast_date": f.forecast_date.isoformat(),
                    "predicted_quantity": float(f.predicted_quantity),
                    "lower_bound": float(f.lower_bound) if f.lower_bound is not None else None,
                    "upper_bound": float(f.upper_bound) if f.upper_bound is not None else None,
                    "generated_at": f.generated_at.isoformat(),
                }
                for f in forecasts
            ],
        }

    def list_forecast_history(self, organization_id: uuid.UUID, limit: int = 100) -> list[dict]:
        rows = self.db.execute(
            select(DemandForecast, Product.sku, Product.name)
            .join(Product, Product.id == DemandForecast.product_id)
            .where(DemandForecast.organization_id == organization_id)
            .order_by(DemandForecast.generated_at.desc(), DemandForecast.forecast_date.asc())
            .limit(limit)
        ).all()
        return [
            {
                "id": str(f.id),
                "product_id": str(f.product_id),
                "sku": sku,
                "product_name": name,
                "forecast_date": f.forecast_date.isoformat(),
                "predicted_quantity": float(f.predicted_quantity),
                "lower_bound": float(f.lower_bound) if f.lower_bound is not None else None,
                "upper_bound": float(f.upper_bound) if f.upper_bound is not None else None,
                "generated_at": f.generated_at.isoformat(),
            }
            for f, sku, name in rows
        ]

    def predict_delay(
        self, organization_id: uuid.UUID, payload: DelayPredictRequest
    ) -> DelayPredictResponse:
        if payload.shipment_id is not None:
            ship = self.db.execute(
                select(Shipment).where(
                    Shipment.organization_id == organization_id,
                    Shipment.id == payload.shipment_id,
                )
            ).scalar_one_or_none()
            if ship is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Shipment not found."
                )
            order = self.db.execute(
                select(Order).where(Order.id == ship.order_id)
            ).scalar_one()
            cust = (
                self.db.execute(
                    select(Customer).where(Customer.id == order.customer_id)
                ).scalar_one_or_none()
                if order.customer_id
                else None
            )
            items = self.db.execute(
                select(OrderItem, Product, Category.name)
                .join(Product, Product.id == OrderItem.product_id)
                .outerjoin(Category, Category.id == Product.category_id)
                .where(OrderItem.order_id == order.id)
            ).all()
            order_qty = sum(i.quantity for i, _, _ in items) or 1
            order_val = float(order.total_amount)
            cat_name = items[0][2] or "General" if items else payload.category_name
            sched_days = (
                max(0, (ship.estimated_delivery_date - order.order_date.date()).days)
                if ship.estimated_delivery_date
                else payload.scheduled_shipping_days
            )
            res = predict_shipment_delay(
                shipping_mode=ship.shipping_mode,
                scheduled_shipping_days=sched_days,
                category_name=cat_name,
                customer_segment=cust.customer_segment if cust else payload.customer_segment,
                order_region=cust.region if cust else payload.order_region,
                market=payload.market,
                order_date=order.order_date,
                order_quantity=order_qty,
                order_value=order_val,
            )
            _, meta = get_artifact_registry().get_delay_model()
            mv = self._ensure_model_version_row(meta, "delay_classifier_model.joblib")
            self.db.add(
                ShipmentPrediction(
                    organization_id=organization_id,
                    shipment_id=ship.id,
                    model_version_id=mv.id,
                    delay_probability=Decimal(str(res["delay_probability"])),
                    risk_level=res["risk_level"],
                    predicted_class=res["predicted_class"],
                    explanation_json={
                        "top_contributing_factors": res["top_contributing_factors"],
                        "recommended_mitigations": res["recommended_mitigations"],
                    },
                    input_snapshot_json=res["input_snapshot"],
                    predicted_at=res["predicted_at"],
                )
            )
            self.db.commit()
            return DelayPredictResponse(
                shipment_id=ship.id,
                predicted_class=res["predicted_class"],
                delay_probability=res["delay_probability"],
                risk_level=res["risk_level"],
                top_contributing_factors=res["top_contributing_factors"],
                recommended_mitigations=res["recommended_mitigations"],
                model_name=res["model_name"],
                model_display_name=res["model_display_name"],
                model_version=res["model_version"],
                predicted_at=res["predicted_at"],
                explanation_disclaimer=res["explanation_disclaimer"],
            )

        res = predict_shipment_delay(
            shipping_mode=payload.shipping_mode,
            scheduled_shipping_days=payload.scheduled_shipping_days,
            category_name=payload.category_name,
            customer_segment=payload.customer_segment,
            order_region=payload.order_region,
            market=payload.market,
            order_date=datetime.now(UTC),
            order_quantity=payload.order_quantity,
            order_value=payload.order_value,
        )
        return DelayPredictResponse(
            shipment_id=None,
            predicted_class=res["predicted_class"],
            delay_probability=res["delay_probability"],
            risk_level=res["risk_level"],
            top_contributing_factors=res["top_contributing_factors"],
            recommended_mitigations=res["recommended_mitigations"],
            model_name=res["model_name"],
            model_display_name=res["model_display_name"],
            model_version=res["model_version"],
            predicted_at=res["predicted_at"],
            explanation_disclaimer=res["explanation_disclaimer"],
        )

    def predict_delay_batch(
        self, organization_id: uuid.UUID, shipment_ids: list[uuid.UUID]
    ) -> list[DelayPredictResponse]:
        return [
            self.predict_delay(organization_id, DelayPredictRequest(shipment_id=sid))
            for sid in shipment_ids
        ]

    def get_shipment_predictions(
        self, organization_id: uuid.UUID, shipment_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        rows = self.db.execute(
            select(ShipmentPrediction)
            .where(
                ShipmentPrediction.organization_id == organization_id,
                ShipmentPrediction.shipment_id == shipment_id,
            )
            .order_by(ShipmentPrediction.predicted_at.desc())
        ).scalars().all()
        return [
            {
                "id": str(r.id),
                "shipment_id": str(r.shipment_id),
                "delay_probability": float(r.delay_probability),
                "risk_level": r.risk_level,
                "predicted_class": r.predicted_class,
                "explanation": r.explanation_json,
                "predicted_at": r.predicted_at.isoformat(),
            }
            for r in rows
        ]

    def list_models(self) -> list[ModelSummaryOut]:
        registry = get_artifact_registry()
        items: list[ModelSummaryOut] = []
        loaders = [registry.get_demand_model, registry.get_delay_model]
        for idx, loader in enumerate(loaders, start=1):
            try:
                _, meta = loader()
                items.append(
                    ModelSummaryOut(
                        id=f"model-{idx}",
                        model_name=meta["model_name"],
                        display_name=meta["display_name"],
                        model_type=meta["model_type"],
                        version=meta["version"],
                        dataset_source=meta["dataset_source"],
                        dataset_hash=meta["dataset_hash"],
                        training_date=meta["training_date"],
                        is_active=True,
                        validation_metrics=meta["validation_metrics"],
                        test_metrics=meta["test_metrics"],
                    )
                )
            except FileNotFoundError:
                continue
        return items

    def get_model_metadata_by_id(self, model_id: str) -> dict[str, Any]:
        registry = get_artifact_registry()
        if model_id in {"model-1", "demand"}:
            _, meta = registry.get_demand_model()
            return meta
        if model_id in {"model-2", "delay"}:
            _, meta = registry.get_delay_model()
            return meta
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found.")
