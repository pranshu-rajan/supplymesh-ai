import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.models.catalog import Warehouse
from app.schemas.intel import (
    DisruptionIntelOut,
    FxRatesOut,
    GeocodeOut,
    IntelCapabilitiesOut,
    WarehouseWeatherOut,
    WeatherRiskOut,
)
from app.services.external_intel_service import (
    fetch_fx_rates,
    fetch_weather_risk,
    geocode_places,
    search_disruptions_smart,
)

router = APIRouter(prefix="/intel", tags=["External Intelligence"])


@router.get("/capabilities", response_model=IntelCapabilitiesOut)
def get_intel_capabilities(
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> IntelCapabilitiesOut:
    settings = get_settings()
    return IntelCapabilitiesOut(
        groq_configured=bool(settings.groq_api_key.strip()),
        groq_model=settings.groq_model,
        tavily_configured=bool(settings.tavily_api_key.strip()),
        openrouteservice_configured=bool(settings.ors_api_key.strip()),
        zero_key_apis=["open-meteo", "gdelt_doc_2.0", "frankfurter_ecb", "osrm_photon"],
    )


@router.get("/weather", response_model=WeatherRiskOut)
def get_point_weather(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    return fetch_weather_risk(latitude, longitude)


@router.get("/warehouses-weather", response_model=list[WarehouseWeatherOut])
def get_warehouses_weather(
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> list[WarehouseWeatherOut]:
    org_id: uuid.UUID = _ctx.organization.id
    warehouses = (
        db.execute(
            select(Warehouse)
            .where(Warehouse.organization_id == org_id, Warehouse.operating_status == "active")
            .order_by(Warehouse.warehouse_code.asc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    return [
        WarehouseWeatherOut(
            warehouse_id=str(w.id),
            warehouse_code=w.warehouse_code,
            warehouse_name=w.name,
            city=w.city,
            country=w.country,
            weather=WeatherRiskOut(**fetch_weather_risk(w.latitude, w.longitude)),
        )
        for w in warehouses
    ]


@router.get("/disruptions", response_model=DisruptionIntelOut)
def get_global_disruptions(
    query: str = Query(
        default="global supply chain port congestion freight disruption",
        min_length=2,
        max_length=200,
    ),
    use_tavily: bool = Query(default=False),
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    return search_disruptions_smart(query, prefer_tavily=use_tavily)


@router.get("/fx", response_model=FxRatesOut)
def get_currency_rates(
    base_currency: str | None = Query(default=None, min_length=3, max_length=3),
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    base = base_currency or ctx.organization.base_currency or "USD"
    return fetch_fx_rates(base)


@router.get("/geocode", response_model=GeocodeOut)
def search_geocode(
    q: str = Query(min_length=2, max_length=150),
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict:
    return geocode_places(q)
