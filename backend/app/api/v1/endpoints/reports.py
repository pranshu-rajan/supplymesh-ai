import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.catalog import Supplier, SupplierPerformance
from app.models.intelligence import RoutePlan, ShipmentPrediction, Simulation
from app.models.operations import Order, Shipment
from app.services.inventory_service import InventoryService
from app.services.ml_service import MLService
from app.services.warehouse_service import WarehouseService
from app.utils.csv_utils import generate_sanitized_csv

router = APIRouter(tags=["Reports & Analytics"])

SUPPORTED_REPORTS = {
    "sales",
    "inventory",
    "demand_forecasts",
    "supplier_performance",
    "warehouse_utilization",
    "shipment_performance",
    "delivery_risk",
    "route_optimization",
    "scenario_comparison",
    "model_evaluation",
}


@router.get("/reports/{report_type}")
def get_report(
    report_type: str,
    export_format: str = Query(default="json", alias="format", pattern=r"^(json|csv)$"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    warehouse_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
):
    if report_type not in SUPPORTED_REPORTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown report type '{report_type}'.",
        )

    org_id = ctx.organization.id
    rows: list[dict] = []
    data_label = "operational_records"

    if report_type == "sales":
        stmt = (
            select(Order)
            .where(Order.organization_id == org_id)
            .order_by(Order.order_date.desc())
        )
        if warehouse_id:
            stmt = stmt.where(Order.warehouse_id == warehouse_id)
        for o in db.execute(stmt.limit(500)).scalars().all():
            o_d = o.order_date.date()
            if start_date and o_d < start_date:
                continue
            if end_date and o_d > end_date:
                continue
            rows.append(
                {
                    "order_number": o.order_number,
                    "order_date": o_d.isoformat(),
                    "status": o.status,
                    "total_amount": float(o.total_amount),
                    "currency": o.currency,
                    "data_source": o.data_source,
                }
            )
    elif report_type == "inventory":
        inv = InventoryService(db).list_inventory(
            org_id, warehouse_id=warehouse_id, page=1, page_size=500
        )
        for item in inv.items:
            rows.append(
                {
                    "warehouse": item.warehouse_code,
                    "sku": item.sku,
                    "product_name": item.product_name,
                    "on_hand": item.quantity_on_hand,
                    "reserved": item.quantity_reserved,
                    "available": item.available_stock,
                    "reorder_point": item.reorder_point,
                    "is_low_stock": item.is_low_stock,
                }
            )
    elif report_type == "demand_forecasts":
        data_label = "model_predicted"
        rows = MLService(db).list_forecast_history(org_id, limit=500)
    elif report_type == "supplier_performance":
        q = (
            select(SupplierPerformance, Supplier.name, Supplier.supplier_code)
            .join(Supplier, Supplier.id == SupplierPerformance.supplier_id)
            .where(SupplierPerformance.organization_id == org_id)
            .order_by(SupplierPerformance.reliability_score.desc())
        )
        for perf, name, code in db.execute(q).all():
            rows.append(
                {
                    "supplier_code": code,
                    "supplier_name": name,
                    "on_time_rate": float(perf.on_time_delivery_rate),
                    "defect_rate": float(perf.defect_rate),
                    "fulfillment_rate": float(perf.fulfillment_rate),
                    "reliability_score": float(perf.reliability_score),
                    "data_source": perf.data_source,
                }
            )
    elif report_type == "warehouse_utilization":
        for w in WarehouseService(db).list_warehouses(org_id):
            rows.append(
                {
                    "warehouse_code": w.warehouse_code,
                    "name": w.name,
                    "city": w.city,
                    "capacity_m3": float(w.storage_capacity_m3),
                    "used_volume_m3": float(w.used_volume_m3),
                    "utilization_pct": w.utilization_pct,
                    "units_on_hand": w.total_units_on_hand,
                    "low_stock_count": w.low_stock_count,
                }
            )
    elif report_type == "shipment_performance":
        for sh in db.execute(
            select(Shipment).where(Shipment.organization_id == org_id).limit(500)
        ).scalars().all():
            rows.append(
                {
                    "tracking_number": sh.tracking_number,
                    "shipping_mode": sh.shipping_mode,
                    "status": sh.status,
                    "shipping_cost": float(sh.shipping_cost),
                    "estimated_delivery_date": str(sh.estimated_delivery_date or ""),
                    "actual_delivery_date": str(sh.actual_delivery_date or ""),
                }
            )
    elif report_type == "delivery_risk":
        data_label = "model_predicted"
        q = (
            select(ShipmentPrediction, Shipment.tracking_number, Shipment.shipping_mode)
            .join(Shipment, Shipment.id == ShipmentPrediction.shipment_id)
            .where(ShipmentPrediction.organization_id == org_id)
            .order_by(ShipmentPrediction.predicted_at.desc())
            .limit(500)
        )
        for pred, trk, mode in db.execute(q).all():
            rows.append(
                {
                    "tracking_number": trk,
                    "shipping_mode": mode,
                    "delay_probability": float(pred.delay_probability),
                    "risk_level": pred.risk_level,
                    "predicted_at": pred.predicted_at.isoformat(),
                }
            )
    elif report_type == "route_optimization":
        for rp in db.execute(
            select(RoutePlan)
            .where(RoutePlan.organization_id == org_id)
            .order_by(RoutePlan.created_at.desc())
        ).scalars().all():
            rows.append(
                {
                    "id": str(rp.id),
                    "method": rp.optimization_method,
                    "baseline_distance_km": float(rp.baseline_distance_km),
                    "optimized_distance_km": float(rp.optimized_distance_km),
                    "estimated_cost": float(rp.estimated_cost),
                    "distance_source": rp.distance_source,
                    "solver_status": rp.solver_status,
                }
            )
    elif report_type == "scenario_comparison":
        data_label = "simulated"
        for sim in db.execute(
            select(Simulation)
            .where(Simulation.organization_id == org_id)
            .order_by(Simulation.created_at.desc())
        ).scalars().all():
            rows.append(
                {
                    "scenario_name": sim.scenario_name,
                    "scenario_type": sim.scenario_type,
                    "baseline_cost": sim.results_json.get("baseline_cost"),
                    "scenario_cost": sim.results_json.get("scenario_cost"),
                    "cost_increase": sim.results_json.get("estimated_cost_increase"),
                    "affected_orders": sim.results_json.get("affected_order_count"),
                    "potential_stockouts": sim.results_json.get("potential_stockouts"),
                }
            )
    elif report_type == "model_evaluation":
        data_label = "model_evaluation"
        for m in MLService(db).list_models():
            rows.append(
                {
                    "model_name": m.display_name,
                    "model_type": m.model_type,
                    "version": m.version,
                    "dataset_source": m.dataset_source,
                    "dataset_hash": m.dataset_hash,
                    "test_metrics": str(m.test_metrics),
                }
            )

    if export_format == "csv":
        headers = list(rows[0].keys()) if rows else ["message"]
        csv_rows = [[r.get(h, "") for h in headers] for r in rows] if rows else [["No records"]]
        csv_text = generate_sanitized_csv(headers, csv_rows)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={report_type}-report.csv"},
        )

    return {
        "report_type": report_type,
        "data_label": data_label,
        "row_count": len(rows),
        "rows": rows,
    }
