"""FastAPI application entry point for DeviceWatch."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.middleware.error_handler import RequestIDMiddleware, register_exception_handlers


def create_app() -> FastAPI:
    """Create and configure the DeviceWatch FastAPI application."""
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        description="Medical Device Surveillance Intelligence Platform API",
        version=settings.app_version,
        docs_url="/docs" if settings.effective_env != "production" else None,
        redoc_url="/redoc" if settings.effective_env != "production" else None,
    )

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        """Service liveness probe (does not expose secrets or claim DB connectivity)."""
        return {
            "status": "ok",
            "service": "devicewatch-backend",
            "version": settings.app_version,
        }

    return app


app = create_app()
