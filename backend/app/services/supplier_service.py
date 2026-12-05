import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import Organization
from app.models.catalog import Product, Supplier, SupplierProduct
from app.repositories.supplier_repository import SupplierRepository
from app.schemas.common import PaginatedResponse
from app.schemas.suppliers import (
    SupplierCreate,
    SupplierOut,
    SupplierPerformanceOut,
    SupplierProductCreate,
    SupplierProductOut,
    SupplierRiskScoreOut,
    SupplierUpdate,
    SupplierWeightsUpdate,
)
from app.services.audit_service import record_audit_log

DEFAULT_WEIGHTS = {
    "on_time_delivery": 35,
    "product_quality": 25,
    "lead_time_consistency": 20,
    "cost_competitiveness": 10,
    "fulfillment": 10,
}


class SupplierService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SupplierRepository(db)

    def _to_out(self, supplier: Supplier, score: float | None) -> SupplierOut:
        return SupplierOut(
            id=supplier.id,
            organization_id=supplier.organization_id,
            supplier_code=supplier.supplier_code,
            name=supplier.name,
            region=supplier.region,
            expected_lead_time_days=supplier.expected_lead_time_days,
            status=supplier.status,
            data_source=supplier.data_source,
            latest_reliability_score=score,
            has_sufficient_history=score is not None,
            created_at=supplier.created_at,
            updated_at=supplier.updated_at,
        )

    def list_suppliers(
        self,
        organization_id: uuid.UUID,
        *,
        search: str | None = None,
        supplier_status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[SupplierOut]:
        items, total = self.repo.list_paginated(
            organization_id, search=search, status=supplier_status, page=page, page_size=page_size
        )
        scores = self.repo.get_latest_scores(organization_id)
        return PaginatedResponse.create(
            [self._to_out(s, scores.get(s.id)) for s in items], total, page, page_size
        )

    def get_supplier(self, organization_id: uuid.UUID, supplier_id: uuid.UUID) -> SupplierOut:
        s = self.repo.get_by_id(organization_id, supplier_id)
        if s is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
        scores = self.repo.get_latest_scores(organization_id)
        return self._to_out(s, scores.get(s.id))

    def create_supplier(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: SupplierCreate
    ) -> SupplierOut:
        code = payload.supplier_code.strip().upper()
        if self.repo.get_by_code(organization_id, code) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Supplier code already exists in this organization.",
            )
        s = Supplier(
            organization_id=organization_id,
            supplier_code=code,
            name=payload.name.strip(),
            region=payload.region.strip(),
            expected_lead_time_days=payload.expected_lead_time_days,
            status=payload.status,
            data_source="user_entered",
        )
        self.db.add(s)
        self.db.flush()
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="supplier.created",
            entity_type="supplier",
            entity_id=s.id,
        )
        self.db.commit()
        self.db.refresh(s)
        return self._to_out(s, None)

    def update_supplier(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        supplier_id: uuid.UUID,
        payload: SupplierUpdate,
    ) -> SupplierOut:
        s = self.repo.get_by_id(organization_id, supplier_id)
        if s is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
        for field in ("name", "region", "expected_lead_time_days", "status"):
            val = getattr(payload, field)
            if val is not None:
                setattr(s, field, val.strip() if isinstance(val, str) else val)
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="supplier.updated",
            entity_type="supplier",
            entity_id=s.id,
        )
        self.db.commit()
        return self.get_supplier(organization_id, s.id)

    def list_supplier_products(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> list[SupplierProductOut]:
        if self.repo.get_by_id(organization_id, supplier_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
        rows = self.repo.list_supplier_products(organization_id, supplier_id)
        return [
            SupplierProductOut(
                id=sp.id,
                supplier_id=sp.supplier_id,
                product_id=sp.product_id,
                sku=prod.sku,
                product_name=prod.name,
                procurement_price=sp.procurement_price,
                minimum_order_quantity=sp.minimum_order_quantity,
                lead_time_days=sp.lead_time_days,
            )
            for sp, prod in rows
        ]

    def link_supplier_product(
        self,
        organization_id: uuid.UUID,
        supplier_id: uuid.UUID,
        payload: SupplierProductCreate,
    ) -> SupplierProductOut:
        if self.repo.get_by_id(organization_id, supplier_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
        product = self.db.execute(
            select(Product).where(
                Product.organization_id == organization_id, Product.id == payload.product_id
            )
        ).scalar_one_or_none()
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        existing = self.db.execute(
            select(SupplierProduct).where(
                SupplierProduct.organization_id == organization_id,
                SupplierProduct.supplier_id == supplier_id,
                SupplierProduct.product_id == payload.product_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.procurement_price = payload.procurement_price
            existing.minimum_order_quantity = payload.minimum_order_quantity
            existing.lead_time_days = payload.lead_time_days
            sp = existing
        else:
            sp = SupplierProduct(
                organization_id=organization_id,
                supplier_id=supplier_id,
                product_id=payload.product_id,
                procurement_price=payload.procurement_price,
                minimum_order_quantity=payload.minimum_order_quantity,
                lead_time_days=payload.lead_time_days,
            )
            self.db.add(sp)
        self.db.commit()
        self.db.refresh(sp)
        return SupplierProductOut(
            id=sp.id,
            supplier_id=sp.supplier_id,
            product_id=sp.product_id,
            sku=product.sku,
            product_name=product.name,
            procurement_price=sp.procurement_price,
            minimum_order_quantity=sp.minimum_order_quantity,
            lead_time_days=sp.lead_time_days,
        )

    def get_performance(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> list[SupplierPerformanceOut]:
        if self.repo.get_by_id(organization_id, supplier_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
        return [
            SupplierPerformanceOut.model_validate(p)
            for p in self.repo.list_performance(organization_id, supplier_id)
        ]

    def get_weights(self, organization_id: uuid.UUID) -> dict[str, int]:
        org = self.db.execute(
            select(Organization).where(Organization.id == organization_id)
        ).scalar_one_or_none()
        if org and isinstance(org.settings_json, dict):
            w = org.settings_json.get("supplier_weights")
            if isinstance(w, dict) and sum(int(v) for v in w.values()) == 100:
                return {str(k): int(v) for k, v in w.items()}
        return dict(DEFAULT_WEIGHTS)

    def update_weights(
        self, organization_id: uuid.UUID, actor_id: uuid.UUID, payload: SupplierWeightsUpdate
    ) -> dict[str, int]:
        weights = {
            "on_time_delivery": payload.on_time_delivery,
            "product_quality": payload.product_quality,
            "lead_time_consistency": payload.lead_time_consistency,
            "cost_competitiveness": payload.cost_competitiveness,
            "fulfillment": payload.fulfillment,
        }
        if sum(weights.values()) != 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Supplier scoring weights must sum to exactly 100%.",
            )
        org = self.db.execute(
            select(Organization).where(Organization.id == organization_id)
        ).scalar_one()
        settings = dict(org.settings_json or {})
        settings["supplier_weights"] = weights
        org.settings_json = settings
        record_audit_log(
            self.db,
            organization_id=organization_id,
            user_id=actor_id,
            action="supplier_weights.updated",
            entity_type="organization",
            entity_id=organization_id,
            metadata=weights,
        )
        self.db.commit()
        return weights

    def get_risk_score(
        self, organization_id: uuid.UUID, supplier_id: uuid.UUID
    ) -> SupplierRiskScoreOut:
        s = self.repo.get_by_id(organization_id, supplier_id)
        if s is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

        weights = self.get_weights(organization_id)
        perf_list = self.repo.list_performance(organization_id, supplier_id)
        alts = self.repo.find_alternative_suppliers(organization_id, supplier_id)
        scores = self.repo.get_latest_scores(organization_id)
        alt_list = [
            {
                "id": str(a.id),
                "name": a.name,
                "region": a.region,
                "expected_lead_time_days": a.expected_lead_time_days,
                "reliability_score": scores.get(a.id, 0.0),
            }
            for a in alts
        ]

        if not perf_list:
            return SupplierRiskScoreOut(
                supplier_id=s.id,
                supplier_name=s.name,
                reliability_score=None,
                risk_tier="insufficient_data",
                has_sufficient_history=False,
                confidence_note=(
                    "Insufficient historical purchase order & delivery records to compute "
                    "a verified reliability score."
                ),
                weights_used=weights,
                breakdown=None,
                alternative_suppliers=alt_list,
            )

        latest = perf_list[0]
        otd_score = round(float(latest.on_time_delivery_rate) * 100.0, 2)
        quality_score = round((1.0 - float(latest.defect_rate)) * 100.0, 2)
        consistency_score = round(max(0.0, 100.0 - float(latest.lead_time_variance) * 10.0), 2)
        fulfillment_score = round(float(latest.fulfillment_rate) * 100.0, 2)
        cost_score = 75.0
        weighted = round(
            (otd_score * (weights["on_time_delivery"] / 100.0))
            + (quality_score * (weights["product_quality"] / 100.0))
            + (consistency_score * (weights["lead_time_consistency"] / 100.0))
            + (cost_score * (weights["cost_competitiveness"] / 100.0))
            + (fulfillment_score * (weights["fulfillment"] / 100.0)),
            2,
        )
        tier = "low" if weighted >= 80 else "medium" if weighted >= 60 else "high"
        return SupplierRiskScoreOut(
            supplier_id=s.id,
            supplier_name=s.name,
            reliability_score=weighted,
            risk_tier=tier,
            has_sufficient_history=True,
            confidence_note=(
                f"Based on {len(perf_list)} evaluation period(s); source={latest.data_source}."
            ),
            weights_used=weights,
            breakdown={
                "on_time_delivery": otd_score,
                "product_quality": quality_score,
                "lead_time_consistency": consistency_score,
                "cost_competitiveness": cost_score,
                "fulfillment": fulfillment_score,
            },
            alternative_suppliers=alt_list,
        )
