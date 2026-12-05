import math
from dataclasses import dataclass


@dataclass(frozen=True)
class InventoryMetrics:
    available_stock: int
    inventory_position: int
    safety_stock: float
    reorder_point: float
    eoq: float | None
    suggested_order_quantity: int
    assumptions: dict[str, float | int | str]


def compute_available_stock(quantity_on_hand: int, quantity_reserved: int) -> int:
    return quantity_on_hand - quantity_reserved


def compute_inventory_position(
    quantity_on_hand: int, quantity_reserved: int, incoming_quantity: int
) -> int:
    return quantity_on_hand - quantity_reserved + incoming_quantity


def compute_safety_stock(
    daily_demand_std: float, lead_time_days: int, z_score: float = 1.65
) -> float:
    if daily_demand_std <= 0 or lead_time_days <= 0 or z_score <= 0:
        return 0.0
    return round(z_score * daily_demand_std * math.sqrt(lead_time_days), 2)


def compute_reorder_point(
    avg_daily_demand: float,
    daily_demand_std: float,
    lead_time_days: int,
    z_score: float = 1.65,
) -> tuple[float, float]:
    safety_stock = compute_safety_stock(daily_demand_std, lead_time_days, z_score)
    expected_lead_demand = max(0.0, avg_daily_demand) * max(1, lead_time_days)
    return round(expected_lead_demand + safety_stock, 2), safety_stock


def compute_eoq(
    annual_demand: float, ordering_cost: float, annual_holding_cost_per_unit: float
) -> float | None:
    if annual_demand <= 0 or ordering_cost <= 0 or annual_holding_cost_per_unit <= 0:
        return None
    return round(math.sqrt((2.0 * annual_demand * ordering_cost) / annual_holding_cost_per_unit), 2)


def compute_inventory_metrics(
    *,
    quantity_on_hand: int,
    quantity_reserved: int,
    incoming_quantity: int,
    avg_daily_demand: float,
    daily_demand_std: float,
    lead_time_days: int = 7,
    fallback_reorder_level: int = 10,
    unit_cost: float = 10.0,
    z_score: float = 1.65,
    ordering_cost: float = 50.0,
    holding_cost_rate: float = 0.20,
    minimum_order_quantity: int = 1,
) -> InventoryMetrics:
    available = compute_available_stock(quantity_on_hand, quantity_reserved)
    position = compute_inventory_position(quantity_on_hand, quantity_reserved, incoming_quantity)
    rop, safety = compute_reorder_point(avg_daily_demand, daily_demand_std, lead_time_days, z_score)
    effective_rop = rop if avg_daily_demand > 0 else float(fallback_reorder_level)

    annual_demand = max(0.0, avg_daily_demand) * 365.0
    holding_cost_per_unit = max(0.01, unit_cost * holding_cost_rate)
    eoq = compute_eoq(annual_demand, ordering_cost, holding_cost_per_unit)

    suggested = 0
    if position <= effective_rop:
        fallback_target = max(effective_rop * 2.0, float(minimum_order_quantity))
        target_qty = eoq if eoq is not None else fallback_target
        raw_needed = max(0.0, target_qty - max(0, position))
        suggested = max(minimum_order_quantity, math.ceil(raw_needed))

    return InventoryMetrics(
        available_stock=available,
        inventory_position=position,
        safety_stock=safety,
        reorder_point=round(effective_rop, 2),
        eoq=eoq,
        suggested_order_quantity=suggested,
        assumptions={
            "service_level_z": z_score,
            "lead_time_days": lead_time_days,
            "ordering_cost": ordering_cost,
            "holding_cost_rate": holding_cost_rate,
            "minimum_order_quantity": minimum_order_quantity,
            "demand_basis": (
                "observed_history" if avg_daily_demand > 0 else "configured_reorder_level"
            ),
        },
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute geodesic distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)
