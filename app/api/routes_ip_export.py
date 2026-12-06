"""导出接口路由：GET /api/ip/projects/{id}/export?format=md|docx|srt。"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.context import OperatorContext, get_operator_context
from app.ip.export.errors import ExportError
from app.ip.export.filename import build_content_disposition
from app.ip.export.service import export_project

router = APIRouter(prefix="/api/ip", tags=["ip-export"])

ExportFormat = Literal["md", "docx", "srt"]


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_settings_from_app(request: Request) -> Settings:
    return request.app.state.settings


@router.get(
    "/projects/{project_id}/export",
    summary="导出 IP 发布稿（Markdown / Word / SRT 字幕包）",
    responses={
        200: {"description": "导出成功，按 format 返回文件流"},
        401: {"description": "缺少网关注入的登录态"},
        404: {"description": "项目不存在、已软删除或不属于当前组织"},
        409: {"description": "存在未 approved 或未做嘉宾确认的产出"},
        422: {"description": "导出内容残留脱敏占位符，或 format 非法"},
        413: {"description": "产物超过 IP_EXPORT_MAX_BYTES"},
    },
)
def export_project_endpoint(
    project_id: uuid.UUID,
    export_format: ExportFormat = Query(
        alias="format",
        description="md=Markdown 发布稿；docx=Word 发布稿；srt=逐切片 SRT 字幕 zip",
    ),
    context: OperatorContext = Depends(get_operator_context),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_from_app),
) -> Response:
    try:
        result = export_project(
            session,
            project_id=project_id,
            export_format=export_format,
            org_id=context.org_id,
            site_id=context.site_id,
            operator_id=context.operator_id,
            settings=settings,
        )
    except ExportError as exc:
        # 审计已经 add 进会话：先提交再抛，保证被拒的导出也留痕
        session.commit()
        raise HTTPException(status_code=exc.http_status, detail=exc.detail) from exc

    session.commit()
    headers = {
        "Content-Disposition": build_content_disposition(result.file_name),
        "X-Export-Filename": result.file_name,
        "X-Export-Audit-Id": str(result.audit_id),
        "X-Export-Outputs": str(result.output_count),
        "Cache-Control": "no-store",
    }
    return Response(content=result.content, media_type=result.media_type, headers=headers)
