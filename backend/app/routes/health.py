"""Health-check endpoint for BriefReady."""

from fastapi import APIRouter

from app.schemas.contract import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return stateless health status without invoking external services or exposing config."""
    return HealthResponse(status="ok")
