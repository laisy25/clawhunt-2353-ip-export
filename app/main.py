"""应用工厂：uvicorn app.main:app 启动。

只装配本工单的导出路由；真实系统里这张路由表挂在统一的 api 网关下，
网关负责注入 X-Org-Id / X-Site-Id / X-Operator-Id（见 app/core/context.py）。
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.routes_ip_export import router as ip_export_router
from app.core.config import Settings, get_settings
from app.core.db import init_models, make_engine, make_session_factory

API_VERSION = "0.1.0"


def create_app(*, settings: Settings | None = None, engine=None) -> FastAPI:
    settings = settings or get_settings()
    engine = engine or make_engine(settings.db_url)
    if settings.auto_create:
        init_models(engine)

    app = FastAPI(
        title="会员空间平台 · IP 内容助手导出",
        version=API_VERSION,
        description="GET /api/ip/projects/{id}/export?format=md|docx|srt",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.include_router(ip_export_router)

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict:
        return {"status": "ok", "version": API_VERSION, "timezone": settings.timezone}

    return app


app = create_app()
