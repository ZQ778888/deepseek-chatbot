from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agent.search_tool import DeepSeekSearchTool, SearchTool
from app.config import Settings, get_settings
from app.db import Database
from app.routers import agent, chat, sessions
from app.services.chat_service import ChatService, EmptyMessageError
from app.services.model_client import (
    AgentModel,
    DeepSeekChatClient,
    ModelNotConfiguredError,
    UpstreamModelError,
)
from app.store import (
    InvalidMessageError,
    InvalidSessionIdError,
    SessionAlreadyExistsError,
    SessionNotFoundError,
    StoreError,
)

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _json_error(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


def _register_domain_error(
    app: FastAPI,
    exception_type: type[Exception],
    status_code: int,
    detail: str,
) -> None:
    async def handler(_: Request, __: Exception) -> JSONResponse:
        return _json_error(status_code, detail)

    app.add_exception_handler(exception_type, handler)


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(
        _: Request, __: RequestValidationError
    ) -> JSONResponse:
        return _json_error(422, "请求参数校验失败")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail},
            headers=exc.headers,
        )

    _register_domain_error(app, EmptyMessageError, 400, "消息不能为空")
    _register_domain_error(app, InvalidSessionIdError, 400, "会话 ID 不合法")
    _register_domain_error(app, InvalidMessageError, 400, "消息内容不合法")
    _register_domain_error(
        app, SessionAlreadyExistsError, 400, "会话已存在"
    )
    _register_domain_error(app, SessionNotFoundError, 404, "会话不存在")
    _register_domain_error(
        app, ModelNotConfiguredError, 503, "模型服务未配置"
    )
    _register_domain_error(
        app, UpstreamModelError, 502, "模型服务暂时不可用"
    )
    _register_domain_error(
        app, SQLAlchemyError, 503, "存储服务暂时不可用"
    )
    _register_domain_error(app, StoreError, 503, "存储服务暂时不可用")


def create_app(
    settings: Settings | None = None,
    model_client: AgentModel | None = None,
    database: Database | None = None,
    search_tool: SearchTool | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    database = database or Database.from_path(settings.chatbot_db_path)
    model_client = model_client or DeepSeekChatClient(settings)
    search_tool = search_tool or DeepSeekSearchTool(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        database.create_schema()
        try:
            yield
        finally:
            try:
                await model_client.aclose()
            finally:
                try:
                    await search_tool.aclose()
                finally:
                    database.dispose()

    app = FastAPI(
        title="DeepSeek 聊天机器人 API",
        version="0.3.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.model_client = model_client
    app.state.search_tool = search_tool
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(DEFAULT_CORS_ORIGINS),
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    _install_error_handlers(app)
    app.include_router(chat.router)
    app.include_router(sessions.router)
    app.include_router(agent.router)
    return app


app = create_app()
