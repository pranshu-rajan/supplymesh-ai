import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.services.simulator_service import SimulatorService

router = APIRouter(tags=["What-If Simulator"])


class SimulationRunRequest(BaseModel):
    scenario_name: str = Field(min_length=2, max_length=200)
    scenario_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)


@router.post("/simulations")
def run_simulation(
    payload: SimulationRunRequest,
    ctx: AuthContext = Depends(
        require_roles(
            UserRole.ADMINISTRATOR,
            UserRole.SUPPLY_CHAIN_MANAGER,
            UserRole.LOGISTICS_MANAGER,
            UserRole.DATA_ANALYST,
            allow_demo_read=True,
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    return SimulatorService(db).run_simulation(
        ctx.organization.id,
        ctx.user.id,
        scenario_name=payload.scenario_name,
        scenario_type=payload.scenario_type,
        parameters=payload.parameters,
        is_demo_viewer=(ctx.role == UserRole.DEMO_VIEWER),
    )


@router.get("/simulations")
def list_simulations(
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[dict]:
    return SimulatorService(db).list_simulations(ctx.organization.id)


@router.get("/simulations/{sim_id}")
def get_simulation(
    sim_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    return SimulatorService(db).get_simulation(ctx.organization.id, sim_id)


@router.get("/simulations/{sim_id}/comparison")
def get_simulation_comparison(
    sim_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    sim = SimulatorService(db).get_simulation(ctx.organization.id, sim_id)
    return {
        "scenario_name": sim["scenario_name"],
        "scenario_type": sim["scenario_type"],
        "baseline_cost": sim["results"].get("baseline_cost"),
        "scenario_cost": sim["results"].get("scenario_cost"),
        "estimated_cost_increase": sim["results"].get("estimated_cost_increase"),
        "affected_order_count": sim["results"].get("affected_order_count"),
        "potential_stockouts": sim["results"].get("potential_stockouts"),
        "estimated_delay_impact_days": sim["results"].get("estimated_delay_impact_days"),
    }
