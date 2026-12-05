from pydantic import BaseModel, Field


class IntelCapabilitiesOut(BaseModel):
    groq_configured: bool
    groq_model: str
    tavily_configured: bool
    openrouteservice_configured: bool
    zero_key_apis: list[str]


class WeatherRiskOut(BaseModel):
    status: str
    source: str
    attribution: str
    latitude: float
    longitude: float
    condition: str
    temperature_c: float | None = None
    wind_speed_kmh: float | None = None
    wind_gusts_kmh: float | None = None
    precipitation_mm: float | None = None
    max_3d_precip_prob_pct: float | None = None
    severity: str
    advisory: str


class WarehouseWeatherOut(BaseModel):
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    city: str
    country: str
    weather: WeatherRiskOut


class DisruptionArticleOut(BaseModel):
    title: str
    url: str
    source: str
    published_at: str
    country: str
    snippet: str | None = None


class DisruptionTimelinePoint(BaseModel):
    date: str
    volume_pct: float


class DisruptionIntelOut(BaseModel):
    status: str
    provider: str
    query: str
    articles: list[DisruptionArticleOut]
    timeline: list[DisruptionTimelinePoint]
    error: str | None = None


class FxRatesOut(BaseModel):
    status: str
    source: str
    base: str
    date: str | None = None
    rates: dict[str, float]
    error: str | None = None


class GeocodeResultItem(BaseModel):
    label: str
    city: str
    country: str
    latitude: float
    longitude: float


class GeocodeOut(BaseModel):
    status: str
    source: str
    results: list[GeocodeResultItem]
    error: str | None = None


class CopilotCitationOut(BaseModel):
    label: str
    source_type: str
    route: str | None = None
    url: str | None = None


class CopilotAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1200)
    include_web_intel: bool = False
    include_weather: bool = True
    conversation_history: list[dict[str, str]] = Field(default_factory=list, max_length=8)


class CopilotAskResponse(BaseModel):
    answer: str
    provider: str
    model: str
    grounded_sources: list[str]
    citations: list[CopilotCitationOut]
    warning: str | None = None
