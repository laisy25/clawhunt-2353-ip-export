"""导出主流程：归属校验 → 审批门禁（409）→ 占位符门禁（422）→ 渲染 → 审计。

门禁顺序是固定的：先 409 后 422。理由：存在未批产出时这单本来就不该导出，
此时报"内容里有占位符"会让人误以为改完占位符就能导，掩盖真正卡住的审批。
占位符只扫描会被导出的产出（审批门禁已保证这些产出全部 approved + guest_confirmed）。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.models import IpOutput, IpProject
from app.ip.export.audit import record_export
from app.ip.export.docx_builder import render_docx
from app.ip.export.errors import ExportError
from app.ip.export.filename import MEDIA_TYPES, build_filename
from app.ip.export.markdown import render_markdown
from app.ip.export.meta import ExportMeta
from app.ip.export.placeholders import PlaceholderHit, scan_outputs
from app.ip.export.sections import ContentError, SectionBundle, build_bundle, iter_bundle_outputs
from app.ip.export.srt import build_archive

SUPPORTED_FORMATS = ("md", "docx", "srt")


@dataclass(frozen=True)
class ExportResult:
    content: bytes
    media_type: str
    file_name: str
    output_count: int
    audit_id: uuid.UUID


def _unmet(outputs: list[IpOutput]) -> list[dict]:
    unmet: list[dict] = []
    for output in outputs:
        reasons: list[str] = []
        if output.review_status != "approved":
            reasons.append(f"review_status={output.review_status}")
        if not output.guest_confirmed:
            reasons.append("guest_confirmed=false")
        if reasons:
            unmet.append(
                {
                    "id": str(output.id),
                    "kind": output.kind,
                    "position": output.position,
                    "review_status": output.review_status,
                    "guest_confirmed": bool(output.guest_confirmed),
                    "reasons": reasons,
                }
            )
    return unmet


def _placeholder_payload(hits: list[PlaceholderHit]) -> list[dict]:
    return [
        {"token": hit.token, "output_id": hit.output_id, "kind": hit.kind, "field": hit.field}
        for hit in hits
    ]


def _render(bundle: SectionBundle, meta: ExportMeta, export_format: str, settings: Settings) -> bytes:
    if export_format == "md":
        return render_markdown(bundle, meta).encode("utf-8")
    if export_format == "docx":
        return render_docx(bundle, meta, settings.docx_template)
    if export_format == "srt":
        return build_archive(bundle.clips, meta).content
    raise ExportError(
        code="unsupported_format",
        http_status=422,
        message=f"不支持的导出格式 {export_format}，只接受 md / docx / srt",
        outcome="blocked_format",
    )


def export_project(
    session: Session,
    *,
    project_id: uuid.UUID,
    export_format: str,
    org_id: uuid.UUID,
    site_id: uuid.UUID | None,
    operator_id: uuid.UUID,
    settings: Settings,
    now: datetime | None = None,
) -> ExportResult:
    if export_format not in SUPPORTED_FORMATS:
        raise ExportError(
            code="unsupported_format",
            http_status=422,
            message=f"不支持的导出格式 {export_format}，只接受 md / docx / srt",
            outcome="blocked_format",
        )

    audit_id = uuid.uuid4()
    exported_at = now or settings.now()

    project = session.execute(
        select(IpProject).where(
            IpProject.id == project_id,
            IpProject.org_id == org_id,
            IpProject.deleted_at.is_(None),
        )
    ).scalar_one_or_none()

    if project is None or (
        site_id is not None and project.site_id is not None and project.site_id != site_id
    ):
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=site_id,
            project_id=project_id,
            project_short_id=None,
            operator_id=operator_id,
            export_format=export_format,
            outcome="not_found",
            http_status=404,
            detail={"reason": "项目不存在、已软删除或不属于当前组织/站点"},
        )
        raise ExportError(
            code="project_not_found",
            http_status=404,
            message="项目不存在或不属于当前组织",
            outcome="not_found",
        )

    outputs = list(
        session.execute(
            select(IpOutput)
            .where(IpOutput.project_id == project.id, IpOutput.deleted_at.is_(None))
            .order_by(IpOutput.position, IpOutput.kind)
        ).scalars()
    )

    unmet = _unmet(outputs)
    if unmet:
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=project.site_id,
            project_id=project.id,
            project_short_id=project.short_id,
            operator_id=operator_id,
            export_format=export_format,
            outcome="blocked_unapproved",
            http_status=409,
            output_count=len(outputs),
            detail={"unmet_count": len(unmet), "kinds": sorted({item["kind"] for item in unmet})},
        )
        raise ExportError(
            code="outputs_not_approved",
            http_status=409,
            message=(
                f"存在 {len(unmet)} 条未满足导出条件的产出："
                "需 review_status=approved 且 guest_confirmed=true"
            ),
            outcome="blocked_unapproved",
            extra={"unmet_outputs": unmet},
        )

    try:
        bundle = build_bundle(outputs)
    except ContentError as exc:
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=project.site_id,
            project_id=project.id,
            project_short_id=project.short_id,
            operator_id=operator_id,
            export_format=export_format,
            outcome="blocked_invalid_content",
            http_status=422,
            output_count=len(outputs),
            detail={"reason": str(exc)[:300]},
        )
        raise ExportError(
            code="invalid_output_content",
            http_status=422,
            message=f"产出内容结构不符合导出约定：{exc}",
            outcome="blocked_invalid_content",
        ) from exc

    hits = scan_outputs(iter_bundle_outputs(outputs))
    if hits:
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=project.site_id,
            project_id=project.id,
            project_short_id=project.short_id,
            operator_id=operator_id,
            export_format=export_format,
            outcome="blocked_placeholder",
            http_status=422,
            output_count=len(outputs),
            detail={"hit_count": len(hits), "tokens": [hit.token for hit in hits][:20]},
        )
        raise ExportError(
            code="placeholder_residue",
            http_status=422,
            message=(
                f"导出内容残留 {len(hits)} 处脱敏占位符"
                f"（{', '.join(hit.token for hit in hits[:3])}），请回填后重导"
            ),
            outcome="blocked_placeholder",
            extra={"placeholders": _placeholder_payload(hits)},
        )

    meta = ExportMeta(
        project_short_id=project.short_id,
        export_format=export_format,
        exported_at=exported_at,
        timezone=settings.timezone,
        operator_id=str(operator_id),
        audit_id=audit_id,
    )

    try:
        content = _render(bundle, meta, export_format, settings)
    except ContentError as exc:  # 渲染阶段的二次防御
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=project.site_id,
            project_id=project.id,
            project_short_id=project.short_id,
            operator_id=operator_id,
            export_format=export_format,
            outcome="blocked_invalid_content",
            http_status=422,
            output_count=len(outputs),
            detail={"reason": str(exc)[:300]},
        )
        raise ExportError(
            code="invalid_output_content",
            http_status=422,
            message=f"产出内容结构不符合导出约定：{exc}",
            outcome="blocked_invalid_content",
        ) from exc

    if len(content) > settings.max_export_bytes:
        record_export(
            session,
            audit_id=audit_id,
            org_id=org_id,
            site_id=project.site_id,
            project_id=project.id,
            project_short_id=project.short_id,
            operator_id=operator_id,
            export_format=export_format,
            outcome="blocked_too_large",
            http_status=413,
            output_count=len(outputs),
            detail={"byte_size": len(content), "limit": settings.max_export_bytes},
        )
        raise ExportError(
            code="export_too_large",
            http_status=413,
            message=f"导出产物 {len(content)} 字节，超过上限 {settings.max_export_bytes} 字节",
            outcome="blocked_too_large",
        )

    file_name = build_filename(project.short_id, export_format, exported_at)
    record_export(
        session,
        audit_id=audit_id,
        org_id=org_id,
        site_id=project.site_id,
        project_id=project.id,
        project_short_id=project.short_id,
        operator_id=operator_id,
        export_format=export_format,
        outcome="success",
        http_status=200,
        file_name=file_name,
        byte_size=len(content),
        output_count=len(outputs),
    )
    return ExportResult(
        content=content,
        media_type=MEDIA_TYPES[export_format],
        file_name=file_name,
        output_count=len(outputs),
        audit_id=audit_id,
    )
