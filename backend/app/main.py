"""
ScAI Agent Backend - FastAPI 主入口。
启动方式：uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, chat, llm, llm_providers, mcp_services, sessions
from app.config import settings, log_settings_snapshot, ENV_FILE_PATH
from app.logging_config import bind_user_log_context, configure_logging, reset_user_log_context
from app.mcp_manager.manager import mcp_manager
from app.utils.auth_token import verify_access_token

configure_logging(
    log_dir=settings.log_dir,
    level=settings.log_level,
    console_level=settings.log_console_level,
)
log_settings_snapshot()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理。"""
    logger.info("ScAI Agent Backend starting")
    await mcp_manager.initialize()
    logger.info("MCP Manager initialized: tools=%d", len(mcp_manager.tools_map))

    if mcp_manager.tools_map:
        logger.info("Available tools loaded:")
        for tool_name, tool_info in mcp_manager.tools_map.items():
            logger.debug("  - %s: %s", tool_name, tool_info.get("description", "N/A"))
    else:
        logger.warning("No MCP tools loaded")

    yield

    logger.info("Closing MCP connections")
    await mcp_manager.cleanup()
    logger.info("ScAI Agent Backend shutdown complete")


app = FastAPI(
    title="ScAI Agent API",
    description="智能体通用框架后端 API",
    version="0.1.0",
    lifespan=lifespan,
)

# 按你的要求，后端允许所有来源跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _resolve_http_user_id(request: Request) -> str | None:
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None

    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None

    payload = verify_access_token(token)
    if not payload:
        return None

    user_id = str(payload.get("sub") or "").strip()
    if not user_id:
        return None

    return user_id


@app.middleware("http")
async def bind_http_log_user_context(request: Request, call_next):
    user_id = _resolve_http_user_id(request)
    token = bind_user_log_context(user_id)
    try:
        return await call_next(request)
    finally:
        reset_user_log_context(token)

app.include_router(chat.router, prefix="/ws", tags=["WebSocket"])
app.include_router(sessions.router, prefix="/api/sessions", tags=["Sessions"])
app.include_router(llm.router, prefix="/api/llm", tags=["LLM"])
app.include_router(llm_providers.router, prefix="/api/llm/providers", tags=["LLM Providers"])
app.include_router(mcp_services.router, prefix="/api/mcp", tags=["MCP Services"])
app.include_router(auth.router, prefix="/api", tags=["Auth"])


@app.get("/", tags=["Health"])
async def root():
    """健康检查。"""
    return {
        "status": "ok",
        "service": "ScAI Agent Backend",
        "version": "0.1.0",
    }


@app.get("/api/health", tags=["Health"])
async def health_check():
    """详细健康检查。"""
    return {
        "status": "ok",
        "mcp_tools_count": len(mcp_manager.tools_map),
        "mcp_servers_count": len(mcp_manager.sessions),
        "default_llm": f"{settings.default_llm_provider}/{settings.default_llm_model}",
        "env_file": str(ENV_FILE_PATH),
        "clickhouse": {
            "host": settings.clickhouse_host,
            "port": settings.clickhouse_port,
            "database": settings.clickhouse_database,
            "user": settings.clickhouse_user,
        },
    }
