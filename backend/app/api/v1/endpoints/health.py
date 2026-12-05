from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.db.session import check_database_connectivity
from app.ml.inference.registry import get_artifact_registry
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.api_route("/", methods=["GET", "HEAD"], status_code=status.HTTP_200_OK)
def root_info() -> dict[str, str]:
    """Root landing metadata so browser visits and HEAD / checks return 200 OK."""
    settings = get_settings()
    return {
        "service": settings.app_name,
        "status": "ok",
        "environment": settings.app_env,
        "health": "/health",
        "ready": "/ready",
        "docs": "/docs",
        "api_prefix": settings.api_v1_prefix,
    }


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check() -> HealthResponse:
    """Liveness probe used by Render and local orchestration."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check() -> JSONResponse | ReadinessResponse:
    """Readiness probe verifying Neon DB connectivity and ML artifact compatibility."""
    db_ok, db_detail = check_database_connectivity()
    _, ml_status = get_artifact_registry().check_readiness()

    payload = ReadinessResponse(
        status="ready" if db_ok else "degraded",
        database=db_detail,
        ml_artifacts=ml_status,
    )
    code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload.model_dump())
