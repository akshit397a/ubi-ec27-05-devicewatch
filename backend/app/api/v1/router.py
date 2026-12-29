"""Root router for DeviceWatch API v1."""

from fastapi import APIRouter

from app.core.config import settings

api_router = APIRouter()


@api_router.get("/health", tags=["Health"])
def api_v1_health() -> dict[str, str]:
    """Versioned liveness probe (does not expose secrets or claim DB connectivity)."""
    return {
        "status": "ok",
        "service": "devicewatch-backend",
        "api_version": "v1",
        "version": settings.app_version,
    }


@api_router.get("/status", tags=["System"])
def api_status() -> dict[str, str]:
    """Basic scaffold status endpoint."""
    return {"api_version": "v1", "status": "scaffolded"}
