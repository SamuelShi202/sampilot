import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.routers import auth, catalog, chat, conversations, documents, health
from app.core.config import settings
from app.core.logging_utils import setup_logging
from app.services.mcp_tools_load_execute import get_cached_mcp_tools, load_mcp_tools
from app.services.skills_registry import skills_registry

setup_logging(settings.app_log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title=settings.app_name)
logger.debug("FastAPI app initialized", extra={"app_name": settings.app_name, "env": settings.app_env, "debug": settings.app_debug})

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
logger.debug("Configuring CORS", extra={"origins": origins})
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1/health", tags=["health"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(documents.router, prefix="/api/v1/documents", tags=["documents"])
app.include_router(chat.router, prefix="/api/v1/chat", tags=["chat"])
app.include_router(conversations.router, prefix="/api/v1/conversations", tags=["conversations"])
app.include_router(catalog.router, prefix="/api/v1", tags=["catalog"])


@app.on_event("startup")
def startup_load_skills() -> None:
    logger.debug("Startup: loading skills registry")
    skills_registry.load_skills()
    logger.debug("Startup: skills loaded", extra={"diagnostics": skills_registry.diagnostics()})


@app.on_event("startup")
async def startup_load_mcp_tools() -> None:
    logger.debug("Startup: loading MCP tools")
    try:
        tools = await load_mcp_tools()
        logger.debug("Startup: MCP tools loaded", extra={"tool_count": len(tools), "tools": list(tools.keys())})
    except Exception as exc:  # noqa: BLE001
        # Keep startup non-fatal if MCP servers are temporarily unavailable.
        cached = get_cached_mcp_tools()
        logger.warning(
            "Startup: MCP tool loading failed",
            extra={"error": str(exc), "cached_tool_count": len(cached)},
        )


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    logger.debug("HTTPException handled", extra={"status_code": exc.status_code, "detail": str(exc.detail)})
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "HTTP_ERROR",
                "message": str(exc.detail),
                "details": {},
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    logger.debug("Validation error handled", extra={"errors": exc.errors()})
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": exc.errors(),
            }
        },
    )


@app.get("/")
def root() -> dict[str, str]:
    logger.debug("Root endpoint called")
    return {"service": settings.app_name, "status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    logger.debug("Root health endpoint called")
    return {"status": "ok"}
