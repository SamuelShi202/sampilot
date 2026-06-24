import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.security import get_current_user_email
from app.services.mcp_tools_load_execute import get_cached_mcp_tools
from app.services.skills_registry import load_skill, skills_registry
from app.tools.datetime_tool import get_current_gmt_time
from app.tools.news_tool import get_latest_hot_news
from app.tools.rag_tool import run_rag_query
from app.tools.weather_tool import get_weather_report

router = APIRouter()
logger = logging.getLogger(__name__)

_BUILTIN_TOOLS = [
    get_current_gmt_time,
    get_weather_report,
    get_latest_hot_news,
    run_rag_query,
]


class CatalogItem(BaseModel):
    name: str
    description: str


@router.get("/skills", response_model=list[CatalogItem])
def list_skills(_: str = Depends(get_current_user_email)) -> list[CatalogItem]:
    logger.debug("catalog list_skills called")
    return [CatalogItem(**skill) for skill in skills_registry.llm_router_skills()]


@router.get("/tools", response_model=list[CatalogItem])
def list_tools(_: str = Depends(get_current_user_email)) -> list[CatalogItem]:
    logger.debug("catalog list_tools called")
    items: list[CatalogItem] = []

    for tool in _BUILTIN_TOOLS:
        items.append(
            CatalogItem(
                name=str(getattr(tool, "name", "")).strip(),
                description=str(getattr(tool, "description", "")).strip(),
            )
        )

    for tool in get_cached_mcp_tools().values():
        items.append(
            CatalogItem(
                name=str(getattr(tool, "name", "")).strip(),
                description=str(getattr(tool, "description", "")).strip(),
            )
        )

    return [item for item in items if item.name]
