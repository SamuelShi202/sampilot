import logging

from fastapi import APIRouter

from app.services.skills_registry import skills_registry

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/live")
def live() -> dict[str, str]:
    logger.debug("health live called")
    return {"status": "live"}


@router.get("/ready")
def ready() -> dict:
    logger.debug("health ready called")
    diagnostics = skills_registry.diagnostics()
    status = "ready" if diagnostics.get("loaded", False) else "degraded"
    return {
        "status": status,
        "skills": diagnostics,
    }
