import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Supplier, SupplierPerformance
from app.models.intelligence import Recommendation, ShipmentPrediction
from app.models.operations import PurchaseOrder, PurchaseOrderItem, Shipment
from app.schemas.common import PaginatedResponse
from app.services.audit_service import record_audit_log
from app.services.inventory_service import InventoryService


class RecommendationService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _exists_pending(
        self, organization_id: uuid.UUID, rec_type: str, entity_id: uuid.UUID
    ) -> bool:
        found = self.db.execute(
            select(Recommendation.id).where(
                Recommendation.organization_id == organization_id,
                Recommendation.recommendation_type == rec_type,
                Recommendation.entity_id == entity_id,
                Recommendation.status == "pending",
            )
        ).scalar_one_or_none()
        return found is not None

    def generate_recommendations(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID | None = None
    ) -> dict[str, int]:
        created = 0

        # 1. Reorder recommendations from InventoryService
        for r in InventoryService(self.db).get_reorder_recommendations(organization_id)[:15]:
            if self._exists_pending(organization_id, "reorder", r.product_id):
                continue
            self.db.add(
                Recommendation(
                    organization_id=organization_id,
                    recommendation_type="reorder",
                    entity_type="product",
                    entity_id=r.product_id,
                    priority="high" if r.available_stock <= 0 else "medium",
                    explanation=(
                        f"Replenish {r.suggested_purchase_quantity} units of {r.sku} "
                        f"({r.product_name}) for {r.warehouse_name}."
                    ),
                    evidence_json={
                        "sku": r.sku,
                        "warehouse_id": str(r.warehouse_id),
                        "warehouse_name": r.warehouse_name,
                        "available_stock": r.available_stock,
                        "inventory_position": r.inventory_position,
                        "reorder_point": r.reorder_point,
                        "suggested_quantity": r.suggested_purchase_quantity,
                        "supplier_id": str(r.preferred_supplier_id)
                        if r.preferred_supplier_id
                        else None,
                        "supplier_name": r.preferred_supplier_name,
                    },
                    estimated_impact_json={
                        "stockout_prevention": True,
                        "projected_stockout_date": str(r.projected_stockout_date)
                        if r.projected_stockout_date
                        else None,
                    },
                    status="pending",
                )
            )
            created += 1

        # 2. High-risk shipment shipping-mode review
        high_preds = self.db.execute(
            select(ShipmentPrediction, Shipment)
            .join(Shipment, Shipment.id == ShipmentPrediction.shipment_id)
            .where(
                ShipmentPrediction.organization_id == organization_id,
                ShipmentPrediction.risk_level.in_(["high", "critical"]),
            )
            .limit(10)
        ).all()
        for pred, sh in high_preds:
            if self._exists_pending(organization_id, "change_shipping_mode", sh.id):
                continue
            self.db.add(
                Recommendation(
                    organization_id=organization_id,
                    recommendation_type="change_shipping_mode",
                    entity_type="shipment",
                    entity_id=sh.id,
                    priority="high" if pred.risk_level == "critical" else "medium",
                    explanation=(
                        f"Review shipping mode for {sh.tracking_number} "
                        f"(predicted delay risk {float(pred.delay_probability):.1%})."
                    ),
                    evidence_json={
                        "tracking_number": sh.tracking_number,
                        "current_mode": sh.shipping_mode,
                        "delay_probability": float(pred.delay_probability),
                    },
                    estimated_impact_json={"delay_risk_reduction": "potential_upgrade"},
                    status="pending",
                )
            )
            created += 1

        # 3. Low-reliability supplier review
        low_sups = self.db.execute(
            select(SupplierPerformance, Supplier)
            .join(Supplier, Supplier.id == SupplierPerformance.supplier_id)
            .where(
                SupplierPerformance.organization_id == organization_id,
                SupplierPerformance.reliability_score < 65,
            )
            .limit(10)
        ).all()
        for perf, sup in low_sups:
            if self._exists_pending(organization_id, "review_supplier", sup.id):
                continue
            self.db.add(
                Recommendation(
                    organization_id=organization_id,
                    recommendation_type="review_supplier",
                    entity_type="supplier",
                    entity_id=sup.id,
                    priority="medium",
                    explanation=(
                        f"Review supplier {sup.name} due to reliability score "
                        f"{float(perf.reliability_score)}/100."
                    ),
                    evidence_json={
                        "supplier_code": sup.supplier_code,
                        "reliability_score": float(perf.reliability_score),
                    },
                    estimated_impact_json={"supply_continuity": "mitigate_lead_time_risk"},
                    status="pending",
                )
            )
            created += 1

        if actor_id is not None:
            record_audit_log(
                self.db,
                organization_id=organization_id,
                user_id=actor_id,
                action="recommendations.generated",
                entity_type="organization",
                entity_id=organization_id,
                metadata={"created": created},
            )
        self.db.commit()
        return {"created": created}

    def list_recommendations(
        self,
        organization_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[dict]:
        base = select(Recommendation).where(Recommendation.organization_id == organization_id)
        count_q = select(func.count(Recommendation.id)).where(
            Recommendation.organization_id == organization_id
        )
        if status_filter:
            base = base.where(Recommendation.status == status_filter)
            count_q = count_q.where(Recommendation.status == status_filter)
        total = int(self.db.execute(count_q).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(Recommendation.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        items = [
            {
                "id": str(r.id),
                "recommendation_type": r.recommendation_type,
                "entity_type": r.entity_type,
                "entity_id": str(r.entity_id),
                "priority": r.priority,
                "explanation": r.explanation,
                "evidence": r.evidence_json,
                "estimated_impact": r.estimated_impact_json,
                "status": r.status,
                "approved_by": str(r.approved_by) if r.approved_by else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
        return PaginatedResponse.create(items, total, page, page_size)

    def approve_recommendation(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, rec_id: uuid.UUID
    ) -> dict:
        rec = self.db.execute(
            select(Recommendation).where(
                Recommendation.organization_id == organization_id, Recommendation.id == rec_id
            )
        ).scalar_one_or_none()
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found."
            )
        if rec.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Recommendation already {rec.status}.",
            )

        rec.status = "approved"
        rec.approved_by = actor_id
        draft_po_number: str | None = None

        # Only upon explicit manager approval, create a DRAFT purchase order if supplier is mapped
        ev = rec.evidence_json or {}
        if (
            rec.recommendation_type == "reorder"
            and ev.get("supplier_id")
            and ev.get("warehouse_id")
            and ev.get("suggested_quantity")
        ):
            po_num = f"PO-REC-{str(rec.id)[:8].upper()}"
            po = PurchaseOrder(
                organization_id=organization_id,
                supplier_id=uuid.UUID(str(ev["supplier_id"])),
                warehouse_id=uuid.UUID(str(ev["warehouse_id"])),
                purchase_order_number=po_num,
                order_date=date.today(),
                expected_arrival_date=date.today() + timedelta(days=7),
                status="draft",
                total_cost=Decimal("0"),
                currency="USD",
                data_source="user_entered",
            )
            self.db.add(po)
            self.db.flush()
            self.db.add(
                PurchaseOrderItem(
                    organization_id=organization_id,
                    purchase_order_id=po.id,
                    product_id=rec.entity_id,
                    ordered_quantity=int(ev["suggested_quantity"]),
                    received_quantity=0,
                    unit_cost=Decimal("0"),
                )
            )
            draft_po_number = po_num

        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="recommendation.approved",
            entity_type="recommendation",
            entity_id=rec.id,
            metadata={"draft_po": draft_po_number},
        )
        self.db.commit()
        return {
            "id": str(rec.id),
            "status": rec.status,
            "draft_purchase_order": draft_po_number,
        }

    def reject_recommendation(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, rec_id: uuid.UUID
    ) -> dict:
        rec = self.db.execute(
            select(Recommendation).where(
                Recommendation.organization_id == organization_id, Recommendation.id == rec_id
            )
        ).scalar_one_or_none()
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found."
            )
        if rec.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Recommendation already {rec.status}.",
            )
        rec.status = "rejected"
        rec.approved_by = actor_id
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="recommendation.rejected",
            entity_type="recommendation",
            entity_id=rec.id,
        )
        self.db.commit()
        return {"id": str(rec.id), "status": rec.status}
