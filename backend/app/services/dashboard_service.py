import uuid
from datetime import UTC, date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Customer, Product, Supplier, SupplierPerformance, Warehouse
from app.models.intelligence import DemandForecast, DemandHistory, RiskAlert, ShipmentPrediction
from app.models.operations import Inventory, Order, OrderItem, Shipment
from app.schemas.dashboard import (
    CalculatedRecommendationOut,
    DashboardSummaryOut,
    DashboardTrendsOut,
    DeliveryPerformanceOut,
    DeliveryStatusSlice,
    DemandComparisonPoint,
    InventoryRiskOut,
    RecentAlertPoint,
    RecentOrderPoint,
    RevenueTrendPoint,
    SupplierRankingPoint,
    TopProductPoint,
    WarehouseComparisonPoint,
)
from app.services.inventory_service import InventoryService

KPI_FORMULAS = {
    "total_orders": "COUNT(orders) WHERE status != 'cancelled'",
    "total_revenue": "SUM(order_items.line_total) for non-cancelled orders",
    "gross_profit": "SUM(order_items.line_total - order_items.quantity * products.unit_cost)",
    "on_time_delivery_rate": (
        "COUNT(actual_delivery_date <= estimated_delivery_date) / COUNT(delivered_with_dates)"
    ),
    "total_inventory_value": "SUM(inventory.quantity_on_hand * products.unit_cost)",
    "inventory_turnover": (
        "COGS / total_inventory_value (null when inventory_value = 0 or COGS = 0)"
    ),
}


class DashboardService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _order_filters(
        self,
        organization_id: uuid.UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        warehouse_id: uuid.UUID | None = None,
        region: str | None = None,
    ) -> list:
        clauses = [Order.organization_id == organization_id, Order.status != "cancelled"]
        if start_date:
            clauses.append(Order.order_date >= datetime.combine(start_date, time.min, tzinfo=UTC))
        if end_date:
            clauses.append(Order.order_date <= datetime.combine(end_date, time.max, tzinfo=UTC))
        if warehouse_id:
            clauses.append(Order.warehouse_id == warehouse_id)
        if region:
            subq = select(Customer.id).where(
                Customer.organization_id == organization_id,
                func.lower(Customer.region) == region.strip().lower(),
            )
            clauses.append(Order.customer_id.in_(subq))
        return clauses

    def get_summary(
        self,
        organization_id: uuid.UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        warehouse_id: uuid.UUID | None = None,
        category_id: uuid.UUID | None = None,
        supplier_id: uuid.UUID | None = None,
        region: str | None = None,
    ) -> DashboardSummaryOut:
        del supplier_id  # Reserved for future supplier-attributed sales joins
        notes: list[str] = []
        order_clauses = self._order_filters(
            organization_id,
            start_date=start_date,
            end_date=end_date,
            warehouse_id=warehouse_id,
            region=region,
        )

        total_orders = int(
            self.db.execute(select(func.count(Order.id)).where(*order_clauses)).scalar_one()
        )

        rev_stmt = (
            select(
                func.coalesce(func.sum(OrderItem.line_total), 0),
                func.coalesce(func.sum(OrderItem.quantity * Product.unit_cost), 0),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .join(Product, Product.id == OrderItem.product_id)
            .where(*order_clauses)
        )
        if category_id:
            rev_stmt = rev_stmt.where(Product.category_id == category_id)
        rev_val, cogs_val = self.db.execute(rev_stmt).one()
        total_revenue = round(float(rev_val), 2)
        cogs = round(float(cogs_val), 2)
        gross_profit = round(total_revenue - cogs, 2)

        ship_clauses = [Shipment.organization_id == organization_id]
        if warehouse_id:
            ship_clauses.append(Shipment.warehouse_id == warehouse_id)
        active_shipments = int(
            self.db.execute(
                select(func.count(Shipment.id)).where(
                    *ship_clauses,
                    Shipment.status.in_(
                        ["pending", "dispatched", "in_transit", "out_for_delivery", "delayed"]
                    ),
                )
            ).scalar_one()
        )

        delivered_rows = self.db.execute(
            select(Shipment.estimated_delivery_date, Shipment.actual_delivery_date).where(
                *ship_clauses,
                Shipment.estimated_delivery_date.is_not(None),
                Shipment.actual_delivery_date.is_not(None),
            )
        ).all()
        if delivered_rows:
            on_time = sum(1 for est, act in delivered_rows if act <= est)
            on_time_rate = round((on_time / len(delivered_rows)) * 100.0, 2)
            delayed_rate = round(100.0 - on_time_rate, 2)
        else:
            on_time_rate = None
            delayed_rate = None
            notes.append("No completed deliveries with actual/estimated dates yet.")

        at_risk_ship_ids = set(
            self.db.execute(
                select(Shipment.id).where(*ship_clauses, Shipment.status == "delayed")
            )
            .scalars()
            .all()
        )
        high_risk_pred_ids = set(
            self.db.execute(
                select(ShipmentPrediction.shipment_id).where(
                    ShipmentPrediction.organization_id == organization_id,
                    ShipmentPrediction.risk_level.in_(["high", "critical"]),
                )
            )
            .scalars()
            .all()
        )
        at_risk_shipments = len(at_risk_ship_ids | high_risk_pred_ids)

        inv_clauses = [Inventory.organization_id == organization_id]
        if warehouse_id:
            inv_clauses.append(Inventory.warehouse_id == warehouse_id)
        if category_id:
            inv_clauses.append(Product.category_id == category_id)
        inv_agg = self.db.execute(
            select(
                func.coalesce(func.sum(Inventory.quantity_on_hand * Product.unit_cost), 0),
                func.count(Inventory.id).filter(
                    (Inventory.quantity_on_hand - Inventory.quantity_reserved)
                    <= Product.reorder_level
                ),
            )
            .join(Product, Product.id == Inventory.product_id)
            .where(*inv_clauses)
        ).one()
        total_inventory_value = round(float(inv_agg[0]), 2)
        below_reorder = int(inv_agg[1])

        recs = InventoryService(self.db).get_reorder_recommendations(organization_id)
        projected_stockouts = sum(1 for r in recs if r.projected_stockout_date is not None)

        avg_lead = self.db.execute(
            select(func.avg(Supplier.expected_lead_time_days)).where(
                Supplier.organization_id == organization_id
            )
        ).scalar_one()
        avg_supplier_lead_time = round(float(avg_lead), 2) if avg_lead is not None else None

        avg_ship = self.db.execute(
            select(func.avg(Shipment.shipping_cost)).where(*ship_clauses)
        ).scalar_one()
        avg_shipping_cost = round(float(avg_ship), 2) if avg_ship is not None else None

        inventory_turnover = (
            round(cogs / total_inventory_value, 2)
            if total_inventory_value > 0 and cogs > 0
            else None
        )
        if inventory_turnover is None:
            notes.append("Inventory turnover unavailable until both COGS and inventory value > 0.")

        return DashboardSummaryOut(
            total_orders=total_orders,
            total_revenue=total_revenue,
            gross_profit=gross_profit,
            active_shipments=active_shipments,
            on_time_delivery_rate=on_time_rate,
            delayed_delivery_rate=delayed_rate,
            at_risk_shipments=at_risk_shipments,
            total_inventory_value=total_inventory_value,
            products_below_reorder_level=below_reorder,
            projected_stockouts=projected_stockouts,
            avg_supplier_lead_time=avg_supplier_lead_time,
            avg_shipping_cost=avg_shipping_cost,
            inventory_turnover=inventory_turnover,
            kpi_formulas=KPI_FORMULAS,
            data_notes=notes,
        )

    def get_trends(
        self,
        organization_id: uuid.UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        warehouse_id: uuid.UUID | None = None,
    ) -> DashboardTrendsOut:
        order_clauses = self._order_filters(
            organization_id, start_date=start_date, end_date=end_date, warehouse_id=warehouse_id
        )
        orders = self.db.execute(
            select(Order.order_date, Order.total_amount)
            .where(*order_clauses)
            .order_by(Order.order_date.asc())
        ).all()
        rev_by_day: dict[str, list[float]] = {}
        for o_date, total_amt in orders:
            day_key = o_date.date().isoformat()
            rev_by_day.setdefault(day_key, []).append(float(total_amt))

        revenue_series = [
            RevenueTrendPoint(
                period=day,
                revenue=round(sum(vals), 2),
                orders_count=len(vals),
            )
            for day, vals in sorted(rev_by_day.items())[-30:]
        ]

        demand_rows = self.db.execute(
            select(DemandHistory.demand_date, func.sum(DemandHistory.observed_quantity))
            .where(DemandHistory.organization_id == organization_id)
            .group_by(DemandHistory.demand_date)
            .order_by(DemandHistory.demand_date.asc())
        ).all()
        forecast_rows = self.db.execute(
            select(DemandForecast.forecast_date, func.sum(DemandForecast.predicted_quantity))
            .where(DemandForecast.organization_id == organization_id)
            .group_by(DemandForecast.forecast_date)
            .order_by(DemandForecast.forecast_date.asc())
        ).all()
        obs_map = {d.isoformat(): round(float(q), 2) for d, q in demand_rows[-30:]}
        fc_map = {d.isoformat(): round(float(q), 2) for d, q in forecast_rows[:30]}
        all_periods = sorted(set(obs_map.keys()) | set(fc_map.keys()))
        demand_series = [
            DemandComparisonPoint(
                period=p,
                observed_demand=obs_map.get(p, 0.0),
                forecast_demand=fc_map.get(p),
            )
            for p in all_periods[-45:]
        ]

        return DashboardTrendsOut(revenue_series=revenue_series, demand_series=demand_series)

    def get_delivery_performance(self, organization_id: uuid.UUID) -> DeliveryPerformanceOut:
        ship_rows = self.db.execute(
            select(Shipment.status, func.count(Shipment.id))
            .where(Shipment.organization_id == organization_id)
            .group_by(Shipment.status)
        ).all()
        breakdown = [DeliveryStatusSlice(status=s, count=int(c)) for s, c in ship_rows]

        wh_rows = self.db.execute(
            select(
                Warehouse.id,
                Warehouse.name,
                func.coalesce(func.sum(Inventory.quantity_on_hand), 0),
                func.coalesce(func.sum(Inventory.quantity_reserved), 0),
                func.coalesce(func.sum(Inventory.quantity_on_hand * Product.unit_cost), 0),
            )
            .outerjoin(Inventory, Inventory.warehouse_id == Warehouse.id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .where(Warehouse.organization_id == organization_id)
            .group_by(Warehouse.id, Warehouse.name)
            .order_by(Warehouse.name.asc())
        ).all()
        wh_comp = [
            WarehouseComparisonPoint(
                warehouse_id=wid,
                warehouse_name=wname,
                units_on_hand=int(oh),
                units_reserved=int(res),
                inventory_value=round(float(val), 2),
            )
            for wid, wname, oh, res, val in wh_rows
        ]

        suppliers = self.db.execute(
            select(Supplier).where(Supplier.organization_id == organization_id).limit(10)
        ).scalars().all()
        perf_rows = self.db.execute(
            select(SupplierPerformance)
            .where(SupplierPerformance.organization_id == organization_id)
            .order_by(SupplierPerformance.period_end.desc())
        ).scalars().all()
        latest_perf: dict[uuid.UUID, float] = {}
        for p in perf_rows:
            if p.supplier_id not in latest_perf:
                latest_perf[p.supplier_id] = float(p.reliability_score)

        rankings = [
            SupplierRankingPoint(
                supplier_id=s.id,
                supplier_name=s.name,
                region=s.region,
                reliability_score=latest_perf.get(s.id),
                expected_lead_time_days=s.expected_lead_time_days,
            )
            for s in suppliers
        ]
        rankings.sort(key=lambda r: r.reliability_score or -1.0, reverse=True)

        return DeliveryPerformanceOut(
            delivery_status_breakdown=breakdown,
            warehouse_comparison=wh_comp,
            supplier_rankings=rankings,
        )

    def get_inventory_risk(self, organization_id: uuid.UUID) -> InventoryRiskOut:
        inv_rows = self.db.execute(
            select(Inventory, Product.reorder_level)
            .join(Product, Product.id == Inventory.product_id)
            .where(Inventory.organization_id == organization_id)
        ).all()
        healthy = low = out_of_stock = overstock = 0
        for inv, reorder_level in inv_rows:
            avail = inv.quantity_on_hand - inv.quantity_reserved
            if avail <= 0:
                out_of_stock += 1
            elif avail <= reorder_level:
                low += 1
            elif avail > max(reorder_level * 4, 200):
                overstock += 1
            else:
                healthy += 1

        risk_dist = [
            {"bucket": "Healthy", "count": healthy},
            {"bucket": "Low Stock", "count": low},
            {"bucket": "Out of Stock", "count": out_of_stock},
            {"bucket": "Overstock", "count": overstock},
        ]

        top_rows = self.db.execute(
            select(
                Product.id,
                Product.sku,
                Product.name,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
                func.coalesce(func.sum(OrderItem.line_total), 0).label("rev"),
            )
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.organization_id == organization_id, Order.status != "cancelled")
            .group_by(Product.id, Product.sku, Product.name)
            .order_by(func.sum(OrderItem.line_total).desc())
            .limit(5)
        ).all()
        top_products = [
            TopProductPoint(
                product_id=pid,
                sku=sku,
                name=name,
                units_sold=int(qty),
                revenue=round(float(rev), 2),
            )
            for pid, sku, name, qty, rev in top_rows
        ]

        recent_orders_rows = self.db.execute(
            select(Order)
            .where(Order.organization_id == organization_id)
            .order_by(Order.order_date.desc())
            .limit(5)
        ).scalars().all()
        recent_orders = [
            RecentOrderPoint(
                id=o.id,
                order_number=o.order_number,
                status=o.status,
                total_amount=round(float(o.total_amount), 2),
                order_date=o.order_date.isoformat(),
            )
            for o in recent_orders_rows
        ]

        alert_rows = self.db.execute(
            select(RiskAlert)
            .where(RiskAlert.organization_id == organization_id)
            .order_by(RiskAlert.created_at.desc())
            .limit(5)
        ).scalars().all()
        recent_alerts = [
            RecentAlertPoint(
                id=a.id,
                title=a.title,
                severity=a.severity,
                status=a.status,
                created_at=a.created_at.isoformat(),
            )
            for a in alert_rows
        ]

        return InventoryRiskOut(
            risk_distribution=risk_dist,
            top_selling_products=top_products,
            recent_orders=recent_orders,
            recent_alerts=recent_alerts,
        )

    def get_recommendations(self, organization_id: uuid.UUID) -> list[CalculatedRecommendationOut]:
        recs: list[CalculatedRecommendationOut] = []
        reorders = InventoryService(self.db).get_reorder_recommendations(organization_id)
        for r in reorders[:5]:
            recs.append(
                CalculatedRecommendationOut(
                    recommendation_type="reorder",
                    priority="high" if r.available_stock <= 0 else "medium",
                    title=f"Replenish {r.sku} ({r.product_name}) at {r.warehouse_name}",
                    evidence=(
                        f"Available={r.available_stock}, "
                        f"Inventory Position={r.inventory_position}, "
                        f"Reorder Point={r.reorder_point}"
                    ),
                    suggested_action=(
                        f"Create Purchase Order for {r.suggested_purchase_quantity} units"
                        + (
                            f" from {r.preferred_supplier_name}"
                            if r.preferred_supplier_name
                            else ""
                        )
                    ),
                    target_date=r.projected_stockout_date,
                )
            )
        return recs
