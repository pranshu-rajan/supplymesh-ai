import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, SupplierPerformance, Warehouse
from app.models.enums import AlertSeverity, AlertStatus
from app.models.intelligence import RiskAlert, ShipmentPrediction
from app.models.operations import Inventory, PurchaseOrder, Shipment
from app.schemas.common import PaginatedResponse
from app.services.audit_service import record_audit_log
from app.services.warehouse_service import WarehouseService

ALLOWED_ALERT_TRANSITIONS = {
    AlertStatus.OPEN: {AlertStatus.ACKNOWLEDGED, AlertStatus.IN_PROGRESS, AlertStatus.RESOLVED},
    AlertStatus.ACKNOWLEDGED: {AlertStatus.IN_PROGRESS, AlertStatus.RESOLVED},
    AlertStatus.IN_PROGRESS: {AlertStatus.RESOLVED},
    AlertStatus.RESOLVED: {AlertStatus.OPEN},
}


class RiskCenterService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _upsert_alert(
        self,
        organization_id: uuid.UUID,
        *,
        alert_type: str,
        severity: AlertSeverity,
        entity_type: str,
        entity_id: uuid.UUID,
        title: str,
        description: str,
        evidence: dict,
        recommendation: str,
        dedup_key: str,
    ) -> bool:
        existing = self.db.execute(
            select(RiskAlert).where(
                RiskAlert.organization_id == organization_id,
                RiskAlert.deduplication_key == dedup_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            # Update evidence/severity idempotently without creating duplicate alert rows
            existing.severity = severity
            existing.description = description
            existing.evidence_json = evidence
            existing.recommendation = recommendation
            return False

        self.db.add(
            RiskAlert(
                organization_id=organization_id,
                alert_type=alert_type,
                severity=severity,
                entity_type=entity_type,
                entity_id=entity_id,
                title=title[:200],
                description=description,
                evidence_json=evidence,
                recommendation=recommendation,
                status=AlertStatus.OPEN,
                deduplication_key=dedup_key[:160],
            )
        )
        return True

    def scan_and_generate_alerts(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID | None = None
    ) -> dict[str, int]:
        """Idempotently scan all operational & ML tables for supply chain risks."""
        created_count = 0

        # 1. High / Critical Shipment Delay Predictions
        pred_rows = self.db.execute(
            select(ShipmentPrediction, Shipment.tracking_number)
            .join(Shipment, Shipment.id == ShipmentPrediction.shipment_id)
            .where(
                ShipmentPrediction.organization_id == organization_id,
                ShipmentPrediction.risk_level.in_(["high", "critical"]),
            )
        ).all()
        for pred, tracking in pred_rows:
            sev = (
                AlertSeverity.CRITICAL if pred.risk_level == "critical" else AlertSeverity.HIGH
            )
            if self._upsert_alert(
                organization_id,
                alert_type="shipment_delay_risk",
                severity=sev,
                entity_type="shipment",
                entity_id=pred.shipment_id,
                title=f"High delay risk on shipment {tracking}",
                description=(
                    f"Pre-dispatch delay probability estimated at "
                    f"{float(pred.delay_probability):.1%}."
                ),
                evidence={
                    "delay_probability": float(pred.delay_probability),
                    "risk_level": pred.risk_level,
                },
                recommendation="Review shipping mode upgrade or expedite warehouse handoff.",
                dedup_key=f"delay:{pred.shipment_id}",
            ):
                created_count += 1

        # 2. Inventory Shortages & Overstock
        inv_rows = self.db.execute(
            select(Inventory, Product, Warehouse)
            .join(Product, Product.id == Inventory.product_id)
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .where(Inventory.organization_id == organization_id, Product.is_active.is_(True))
        ).all()
        for inv, prod, wh in inv_rows:
            avail = inv.quantity_on_hand - inv.quantity_reserved
            if avail <= prod.reorder_level:
                sev = AlertSeverity.CRITICAL if avail <= 0 else AlertSeverity.HIGH
                if self._upsert_alert(
                    organization_id,
                    alert_type="inventory_shortage",
                    severity=sev,
                    entity_type="inventory",
                    entity_id=inv.id,
                    title=f"Low stock: {prod.sku} at {wh.warehouse_code}",
                    description=(
                        f"Available stock ({avail}) is at or below reorder level "
                        f"({prod.reorder_level})."
                    ),
                    evidence={
                        "available_stock": avail,
                        "reorder_level": prod.reorder_level,
                        "warehouse": wh.warehouse_code,
                    },
                    recommendation=(
                        "Review replenishment recommendation and approve Purchase Order."
                    ),
                    dedup_key=f"shortage:{wh.id}:{prod.id}",
                ):
                    created_count += 1
            elif avail > max(prod.reorder_level * 4, 200) and self._upsert_alert(
                organization_id,
                alert_type="inventory_overstock",
                severity=AlertSeverity.LOW,
                entity_type="inventory",
                entity_id=inv.id,
                title=f"Overstock detected: {prod.sku} at {wh.warehouse_code}",
                description=(
                    f"Available stock ({avail}) exceeds 4x reorder threshold "
                    f"({prod.reorder_level})."
                ),
                evidence={"available_stock": avail, "reorder_level": prod.reorder_level},
                recommendation="Consider transferring excess units to higher-demand hubs.",
                dedup_key=f"overstock:{wh.id}:{prod.id}",
            ):
                created_count += 1

        # 3. Low Supplier Reliability (< 65)
        sup_rows = self.db.execute(
            select(SupplierPerformance, Supplier)
            .join(Supplier, Supplier.id == SupplierPerformance.supplier_id)
            .where(
                SupplierPerformance.organization_id == organization_id,
                SupplierPerformance.reliability_score < 65,
            )
        ).all()
        for perf, sup in sup_rows:
            if self._upsert_alert(
                organization_id,
                alert_type="supplier_reliability",
                severity=AlertSeverity.MEDIUM,
                entity_type="supplier",
                entity_id=sup.id,
                title=f"Low supplier reliability: {sup.name}",
                description=(
                    f"Latest weighted reliability score is {float(perf.reliability_score)}/100."
                ),
                evidence={
                    "reliability_score": float(perf.reliability_score),
                    "on_time_rate": float(perf.on_time_delivery_rate),
                    "defect_rate": float(perf.defect_rate),
                },
                recommendation="Review supplier performance and evaluate alternative suppliers.",
                dedup_key=f"supplier_risk:{sup.id}",
            ):
                created_count += 1

        # 4. Unfulfilled / Overdue Purchase Orders
        today = date.today()
        overdue_pos = self.db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.status.in_(["ordered", "partially_received"]),
                PurchaseOrder.expected_arrival_date < today,
            )
        ).scalars().all()
        for po in overdue_pos:
            if self._upsert_alert(
                organization_id,
                alert_type="overdue_purchase_order",
                severity=AlertSeverity.HIGH,
                entity_type="purchase_order",
                entity_id=po.id,
                title=f"Overdue PO {po.purchase_order_number}",
                description=f"Expected arrival date ({po.expected_arrival_date}) has passed.",
                evidence={
                    "expected_arrival_date": str(po.expected_arrival_date),
                    "status": po.status,
                },
                recommendation="Follow up with supplier on inbound shipment ETA.",
                dedup_key=f"overdue_po:{po.id}",
            ):
                created_count += 1

        # 5. Abnormally High Delivery Cost (> 2.5x organization average)
        avg_ship_cost = self.db.execute(
            select(func.avg(Shipment.shipping_cost)).where(
                Shipment.organization_id == organization_id, Shipment.shipping_cost > 0
            )
        ).scalar_one()
        if avg_ship_cost is not None and float(avg_ship_cost) > 0:
            threshold = float(avg_ship_cost) * 2.5
            high_cost_ships = self.db.execute(
                select(Shipment).where(
                    Shipment.organization_id == organization_id,
                    Shipment.shipping_cost > threshold,
                )
            ).scalars().all()
            for sh in high_cost_ships:
                if self._upsert_alert(
                    organization_id,
                    alert_type="abnormal_delivery_cost",
                    severity=AlertSeverity.MEDIUM,
                    entity_type="shipment",
                    entity_id=sh.id,
                    title=f"High shipping cost on {sh.tracking_number}",
                    description=(
                        f"Shipping cost (${float(sh.shipping_cost):.2f}) exceeds 2.5x org average "
                        f"(${float(avg_ship_cost):.2f})."
                    ),
                    evidence={
                        "shipping_cost": float(sh.shipping_cost),
                        "org_avg_cost": round(float(avg_ship_cost), 2),
                    },
                    recommendation=(
                        "Audit carrier billing or consolidate deliveries via Route Optimizer."
                    ),
                    dedup_key=f"high_cost_ship:{sh.id}",
                ):
                    created_count += 1

        # 6. Warehouse Capacity Violations (>= 95% utilized)
        for wh in WarehouseService(self.db).list_warehouses(organization_id):
            if wh.utilization_pct >= 95.0 and self._upsert_alert(
                organization_id,
                alert_type="warehouse_capacity",
                severity=AlertSeverity.HIGH,
                entity_type="warehouse",
                entity_id=wh.id,
                title=f"Capacity threshold exceeded at {wh.warehouse_code}",
                description=f"Warehouse volume utilization is {wh.utilization_pct}%.",
                evidence={"utilization_pct": wh.utilization_pct},
                recommendation="Transfer stock to lower-utilization hubs or pause inbound POs.",
                dedup_key=f"wh_cap:{wh.id}",
            ):
                created_count += 1

        if actor_id is not None:
            record_audit_log(
                self.db,
                organization_id=organization_id,
                user_id=actor_id,
                action="risks.scanned",
                entity_type="organization",
                entity_id=organization_id,
                metadata={"new_alerts_created": created_count},
            )
        self.db.commit()
        return {"new_alerts_created": created_count}

    def list_alerts(
        self,
        organization_id: uuid.UUID,
        *,
        severity: str | None = None,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[dict]:
        base = select(RiskAlert).where(RiskAlert.organization_id == organization_id)
        count_q = select(func.count(RiskAlert.id)).where(
            RiskAlert.organization_id == organization_id
        )
        if severity:
            base = base.where(RiskAlert.severity == severity)
            count_q = count_q.where(RiskAlert.severity == severity)
        if status_filter:
            base = base.where(RiskAlert.status == status_filter)
            count_q = count_q.where(RiskAlert.status == status_filter)

        total = int(self.db.execute(count_q).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(RiskAlert.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        items = [
            {
                "id": str(a.id),
                "alert_type": a.alert_type,
                "severity": a.severity,
                "entity_type": a.entity_type,
                "entity_id": str(a.entity_id),
                "title": a.title,
                "description": a.description,
                "evidence": a.evidence_json,
                "recommendation": a.recommendation,
                "status": a.status,
                "assigned_user_id": str(a.assigned_user_id) if a.assigned_user_id else None,
                "created_at": a.created_at.isoformat(),
                "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            }
            for a in rows
        ]
        return PaginatedResponse.create(items, total, page, page_size)

    def get_summary(self, organization_id: uuid.UUID) -> dict:
        sev_rows = self.db.execute(
            select(RiskAlert.severity, func.count(RiskAlert.id))
            .where(
                RiskAlert.organization_id == organization_id,
                RiskAlert.status != AlertStatus.RESOLVED,
            )
            .group_by(RiskAlert.severity)
        ).all()
        status_rows = self.db.execute(
            select(RiskAlert.status, func.count(RiskAlert.id))
            .where(RiskAlert.organization_id == organization_id)
            .group_by(RiskAlert.status)
        ).all()
        return {
            "open_by_severity": {s: int(c) for s, c in sev_rows},
            "by_status": {st: int(c) for st, c in status_rows},
        }

    def update_status(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        alert_id: uuid.UUID,
        next_status: AlertStatus,
    ) -> dict:
        alert = self.db.execute(
            select(RiskAlert).where(
                RiskAlert.organization_id == organization_id, RiskAlert.id == alert_id
            )
        ).scalar_one_or_none()
        if alert is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
        current = AlertStatus(alert.status)
        if next_status != current and next_status not in ALLOWED_ALERT_TRANSITIONS[current]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid alert status transition {current} -> {next_status}.",
            )
        alert.status = next_status
        alert.resolved_at = datetime.now(UTC) if next_status == AlertStatus.RESOLVED else None
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="risk_alert.status_updated",
            entity_type="risk_alert",
            entity_id=alert.id,
            metadata={"status": next_status},
        )
        self.db.commit()
        return {"id": str(alert.id), "status": alert.status}

    def assign_user(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        alert_id: uuid.UUID,
        assigned_user_id: uuid.UUID,
    ) -> dict:
        alert = self.db.execute(
            select(RiskAlert).where(
                RiskAlert.organization_id == organization_id, RiskAlert.id == alert_id
            )
        ).scalar_one_or_none()
        if alert is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
        alert.assigned_user_id = assigned_user_id
        if alert.status == AlertStatus.OPEN:
            alert.status = AlertStatus.ACKNOWLEDGED
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="risk_alert.assigned",
            entity_type="risk_alert",
            entity_id=alert.id,
            metadata={"assigned_user_id": str(assigned_user_id)},
        )
        self.db.commit()
        return {
            "id": str(alert.id),
            "assigned_user_id": str(assigned_user_id),
            "status": alert.status,
        }
