"""API route modules for BriefReady."""

from app.routes.analyze import router as analyze_router
from app.routes.health import router as health_router

__all__ = ["analyze_router", "health_router"]
