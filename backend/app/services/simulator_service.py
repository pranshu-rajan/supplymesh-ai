import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, Warehouse
from app.models.intelligence import Simulation
from app.models.operations import Inventory, Order, OrderItem, Shipment, Vehicle
from app.services.audit_service import record_audit_log

SCENARIO_TYPES = {
    "demand_increase",
    "demand_decrease",
    "supplier_unavailable",
    "supplier_lead_time_increase",
    "warehouse_unavailable",
    "transport_cost_increase",
    "fuel_price_increase",
    "road_segment_unavailable",
    "inventory_shortage",
    "vehicle_capacity_decrease",
}


class SimulatorService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _load_baseline_snapshot(self, organization_id: uuid.UUID) -> dict[str, Any]:
        orders_count = int(
            self.db.execute(
                select(func.count(Order.id)).where(
                    Order.organization_id == organization_id, Order.status != "cancelled"
                )
            ).scalar_one()
        )
        total_revenue = float(
            self.db.execute(
                select(func.coalesce(func.sum(OrderItem.line_total), 0))
                .join(Order, Order.id == OrderItem.order_id)
                .where(Order.organization_id == organization_id, Order.status != "cancelled")
            ).scalar_one()
        )
        shipping_cost = float(
            self.db.execute(
                select(func.coalesce(func.sum(Shipment.shipping_cost), 0)).where(
                    Shipment.organization_id == organization_id
                )
            ).scalar_one()
        )
        inv_rows = self.db.execute(
            select(Inventory, Product, Warehouse)
            .join(Product, Product.id == Inventory.product_id)
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .where(Inventory.organization_id == organization_id)
        ).all()

        total_stock_units = sum(
            max(0, inv.quantity_on_hand - inv.quantity_reserved) for inv, _, _ in inv_rows
        )
        stock_by_wh: dict[str, int] = {}
        holding_cost = 0.0
        low_stock_skus = 0
        for inv, prod, wh in inv_rows:
            avail = max(0, inv.quantity_on_hand - inv.quantity_reserved)
            stock_by_wh[wh.warehouse_code] = stock_by_wh.get(wh.warehouse_code, 0) + avail
            holding_cost += avail * float(prod.unit_cost) * 0.05
            if avail <= prod.reorder_level:
                low_stock_skus += 1

        suppliers = list(
            self.db.execute(
                select(Supplier).where(Supplier.organization_id == organization_id)
            )
            .scalars()
            .all()
        )
        warehouses = list(
            self.db.execute(
                select(Warehouse).where(Warehouse.organization_id == organization_id)
            )
            .scalars()
            .all()
        )
        vehicles = list(
            self.db.execute(
                select(Vehicle).where(Vehicle.organization_id == organization_id)
            )
            .scalars()
            .all()
        )
        total_fleet_cap_kg = sum(float(v.capacity_kg) for v in vehicles)
        avg_lead_days = (
            sum(s.expected_lead_time_days for s in suppliers) / len(suppliers)
            if suppliers
            else 7.0
        )

        baseline_op_cost = round(shipping_cost + holding_cost, 2)
        return {
            "orders_count": orders_count,
            "total_revenue": round(total_revenue, 2),
            "shipping_cost": round(shipping_cost, 2),
            "holding_cost": round(holding_cost, 2),
            "baseline_operational_cost": baseline_op_cost,
            "total_available_units": total_stock_units,
            "low_stock_skus": low_stock_skus,
            "avg_lead_time_days": round(avg_lead_days, 2),
            "total_fleet_capacity_kg": round(total_fleet_cap_kg, 2),
            "stock_by_warehouse": stock_by_wh,
            "suppliers": [
                {
                    "id": str(s.id),
                    "name": s.name,
                    "region": s.region,
                    "lead_time": s.expected_lead_time_days,
                }
                for s in suppliers
            ],
            "warehouses": [
                {"id": str(w.id), "code": w.warehouse_code, "name": w.name, "city": w.city}
                for w in warehouses
            ],
        }

    def run_simulation(
        self,
        organization_id: uuid.UUID,
        actor_id: uuid.UUID,
        *,
        scenario_name: str,
        scenario_type: str,
        parameters: dict[str, Any],
        is_demo_viewer: bool = False,
    ) -> dict[str, Any]:
        if scenario_type not in SCENARIO_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported scenario_type: {scenario_type}",
            )

        base = self._load_baseline_snapshot(organization_id)
        pct = float(parameters.get("percentage", 20.0))
        extra_days = int(parameters.get("extra_days", 5))

        scenario_cost = base["baseline_operational_cost"]
        affected_orders = 0
        potential_stockouts = base["low_stock_skus"]
        delay_impact_days = 0.0
        alt_suppliers: list[dict] = []
        alt_warehouses: list[dict] = []
        mitigations: list[str] = []

        if scenario_type == "demand_increase":
            factor = 1.0 + (pct / 100.0)
            scenario_cost = round(
                base["shipping_cost"] * factor + base["holding_cost"] * 0.9, 2
            )
            affected_orders = max(1, int(round(base["orders_count"] * (pct / 100.0))))
            potential_stockouts = base["low_stock_skus"] + max(1, int(round(pct / 10.0)))
            delay_impact_days = round(pct * 0.04, 2)
            mitigations = [
                f"Increase safety stock buffer by {pct:.0f}% on high-velocity SKUs.",
                "Pre-approve replenishment POs with fastest-lead-time suppliers.",
            ]
        elif scenario_type == "demand_decrease":
            factor = max(0.1, 1.0 - (pct / 100.0))
            scenario_cost = round(
                base["shipping_cost"] * factor + base["holding_cost"] * (1.0 + pct / 200.0), 2
            )
            affected_orders = int(round(base["orders_count"] * (pct / 100.0)))
            potential_stockouts = max(0, base["low_stock_skus"] - 1)
            mitigations = [
                "Pause non-urgent replenishment POs to prevent excess holding cost.",
                "Consolidate lower-frequency outbound shipments.",
            ]
        elif scenario_type == "supplier_unavailable":
            scenario_cost = round(base["baseline_operational_cost"] * 1.18, 2)
            affected_orders = max(1, int(round(base["orders_count"] * 0.15)))
            potential_stockouts = base["low_stock_skus"] + 4
            delay_impact_days = 5.0
            alt_suppliers = base["suppliers"][1:4]
            mitigations = [
                "Re-route open procurement lines to secondary qualified suppliers.",
                "Prioritize inventory allocation for orders with nearest promised dates.",
            ]
        elif scenario_type == "supplier_lead_time_increase":
            scenario_cost = round(base["baseline_operational_cost"] * 1.10, 2)
            affected_orders = max(1, int(round(base["orders_count"] * 0.12)))
            potential_stockouts = base["low_stock_skus"] + max(1, extra_days // 2)
            delay_impact_days = float(extra_days)
            mitigations = [
                f"Recompute safety stock using +{extra_days} day lead-time assumption.",
                "Advance purchase order release schedule earlier by 1 cycle.",
            ]
        elif scenario_type == "warehouse_unavailable":
            wh_count = max(1, len(base["warehouses"]))
            share = 1.0 / wh_count
            scenario_cost = round(base["shipping_cost"] * 1.25 + base["holding_cost"], 2)
            affected_orders = max(1, int(round(base["orders_count"] * share)))
            potential_stockouts = base["low_stock_skus"] + 3
            delay_impact_days = 2.5
            alt_warehouses = base["warehouses"][1:4]
            mitigations = [
                "Run MILP Warehouse Allocation to reassign open orders to active hubs.",
                "Transfer safety stock from backup warehouses.",
            ]
        elif scenario_type in {"transport_cost_increase", "fuel_price_increase"}:
            mult = 1.0 + (pct / 100.0)
            scenario_cost = round(base["shipping_cost"] * mult + base["holding_cost"], 2)
            affected_orders = base["orders_count"]
            delay_impact_days = 0.0
            mitigations = [
                "Run OR-Tools Route Optimizer to consolidate multi-stop deliveries.",
                "Shift non-urgent First Class orders to Standard Class where SLA allows.",
            ]
        elif scenario_type == "road_segment_unavailable":
            scenario_cost = round(base["shipping_cost"] * 1.14 + base["holding_cost"], 2)
            affected_orders = max(1, int(round(base["orders_count"] * 0.20)))
            delay_impact_days = 1.5
            mitigations = [
                "Re-solve shortest-path & CVRP routes excluding blocked corridor.",
                "Dispatch affected shipments from alternate regional warehouse.",
            ]
        elif scenario_type == "inventory_shortage":
            scenario_cost = round(base["baseline_operational_cost"] * 1.15, 2)
            affected_orders = max(1, int(round(base["orders_count"] * (pct / 100.0))))
            potential_stockouts = base["low_stock_skus"] + max(2, int(round(pct / 8.0)))
            delay_impact_days = 3.0
            alt_suppliers = base["suppliers"][:3]
            mitigations = [
                "Freeze low-priority stock reservations and expedite emergency PO.",
                "Split fulfillment across secondary warehouses where stock exists.",
            ]
        elif scenario_type == "vehicle_capacity_decrease":
            scenario_cost = round(
                base["shipping_cost"] * (1.0 + pct / 120.0) + base["holding_cost"], 2
            )
            affected_orders = max(1, int(round(base["orders_count"] * (pct / 100.0))))
            delay_impact_days = round(pct * 0.05, 2)
            mitigations = [
                "Re-optimize CVRP fleet routing with updated vehicle capacity bounds.",
                "Contract supplemental regional carrier capacity for overflow stops.",
            ]

        cost_increase = round(scenario_cost - base["baseline_operational_cost"], 2)
        results_payload = {
            "data_nature": "simulated",
            "baseline_cost": base["baseline_operational_cost"],
            "scenario_cost": scenario_cost,
            "estimated_cost_increase": cost_increase,
            "affected_order_count": affected_orders,
            "potential_stockouts": potential_stockouts,
            "estimated_delay_impact_days": delay_impact_days,
            "alternative_suppliers": alt_suppliers,
            "alternative_warehouses": alt_warehouses,
            "recommended_actions": mitigations,
        }

        sim_id: str | None = None
        if not is_demo_viewer:
            sim = Simulation(
                organization_id=organization_id,
                scenario_name=scenario_name.strip(),
                scenario_type=scenario_type,
                parameters_json=parameters,
                baseline_json=base,
                results_json=results_payload,
                status="completed",
                created_by=actor_id,
            )
            self.db.add(sim)
            self.db.flush()
            record_audit_log(
                self.db,
                organization_id=organization_id,
                user_id=actor_id,
                action="simulation.executed",
                entity_type="simulation",
                entity_id=sim.id,
                metadata={"scenario_type": scenario_type},
            )
            self.db.commit()
            sim_id = str(sim.id)

        return {
            "id": sim_id,
            "scenario_name": scenario_name,
            "scenario_type": scenario_type,
            "parameters": parameters,
            "baseline": base,
            "results": results_payload,
        }

    def list_simulations(self, organization_id: uuid.UUID) -> list[dict]:
        rows = (
            self.db.execute(
                select(Simulation)
                .where(Simulation.organization_id == organization_id)
                .order_by(Simulation.created_at.desc())
                .limit(30)
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": str(s.id),
                "scenario_name": s.scenario_name,
                "scenario_type": s.scenario_type,
                "parameters": s.parameters_json,
                "results": s.results_json,
                "status": s.status,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]

    def get_simulation(self, organization_id: uuid.UUID, sim_id: uuid.UUID) -> dict:
        s = self.db.execute(
            select(Simulation).where(
                Simulation.organization_id == organization_id, Simulation.id == sim_id
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Simulation not found."
            )
        return {
            "id": str(s.id),
            "scenario_name": s.scenario_name,
            "scenario_type": s.scenario_type,
            "parameters": s.parameters_json,
            "baseline": s.baseline_json,
            "results": s.results_json,
            "status": s.status,
            "created_at": s.created_at.isoformat(),
        }
