"""导出审计：每次导出尝试一条记录（成功/409/422/404/413 都写）。

写审计与导出在同一事务：成功时随响应一起提交；被拒时先提交审计再返回错误，
保证"被拒的导出也有痕迹"。操作人只取网关注入的 X-Operator-Id，不读请求体。
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.models import IpExportAudit


def record_export(
    session: Session,
    *,
    audit_id: uuid.UUID,
    org_id: uuid.UUID,
    site_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    project_short_id: str | None,
    operator_id: uuid.UUID,
    export_format: str,
    outcome: str,
    http_status: int,
    file_name: str | None = None,
    byte_size: int = 0,
    output_count: int = 0,
    detail: dict | None = None,
) -> IpExportAudit:
    audit = IpExportAudit(
        id=audit_id,
        org_id=org_id,
        site_id=site_id,
        project_id=project_id,
        project_short_id=project_short_id,
        operator_id=operator_id,
        export_format=export_format,
        outcome=outcome,
        http_status=http_status,
        file_name=file_name,
        byte_size=byte_size,
        output_count=output_count,
        detail=detail,
    )
    session.add(audit)
    session.flush()
    return audit
