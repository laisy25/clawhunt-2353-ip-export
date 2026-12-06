"""IP 内容助手的数据模型（本工单只落导出所需的 3 张表）。

约定（与统一技术约定一致）：
* 主键 UUID；每张业务表带 org_id / site_id / created_at / created_by / updated_at / deleted_at；
* 软删除：deleted_at 非空即视为删除，所有查询都带 deleted_at IS NULL；
* 金额类字段本单没有；内容正文用 JSON 列存（PostgreSQL 上是 JSONB），便于
  产出按小节整体送审、整体确认，避免"一句话一个版本"把审批粒度打碎。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

REVIEW_STATUSES = ("draft", "pending", "approved", "rejected")
OUTPUT_KINDS = ("title", "summary", "guest_intro", "highlights", "timeline", "quotes", "clip")

# JSON 列：PostgreSQL 用 JSONB，其余方言退化为 JSON
CONTENT_JSON = JSON().with_variant(JSONB, "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IpProject(TimestampMixin, Base):
    """节目项目：一次录制 + 一位嘉宾。short_id 用于导出文件名。"""

    __tablename__ = "ip_projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    short_id: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # 工作名，不是发布标题
    guest_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recorded_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("org_id", "short_id", name="uq_ip_projects_org_short_id"),
        CheckConstraint("status in ('active', 'archived')", name="ck_ip_projects_status"),
        Index("ix_ip_projects_org_deleted", "org_id", "deleted_at"),
    )


class IpOutput(TimestampMixin, Base):
    """一条产出（按小节/切片），审批与嘉宾确认都以它为单位。

    内容形态（content JSON）：
        title        {"text": str}
        summary      {"text": str}
        guest_intro  {"name": str, "title": str, "bio": str}
        highlights   {"items": [str, ...]}
        timeline     {"chapters": [{"start_ms": int, "title": str, "summary": str}]}
        quotes       {"items": [{"text": str, "at_ms": int | None}]}
        clip         {"title": str, "start_ms": int, "end_ms": int,
                      "cues": [{"start_ms": int, "end_ms": int, "text": str}]}
    """

    __tablename__ = "ip_outputs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ip_projects.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    guest_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    content: Mapped[dict] = mapped_column(CONTENT_JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("project_id", "kind", "position", name="uq_ip_outputs_project_kind_pos"),
        CheckConstraint(
            "review_status in ('draft', 'pending', 'approved', 'rejected')",
            name="ck_ip_outputs_review_status",
        ),
        Index("ix_ip_outputs_project_kind", "project_id", "kind"),
        Index("ix_ip_outputs_org_deleted", "org_id", "deleted_at"),
    )


class IpExportAudit(Base):
    """每次导出尝试一条审计：成功、409、422 都记，操作人与时间在服务端取，不信客户端。"""

    __tablename__ = "ip_export_audits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    project_short_id: Mapped[str | None] = mapped_column(String(8), nullable=True)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    export_format: Mapped[str] = mapped_column(String(8), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detail: Mapped[dict | None] = mapped_column(CONTENT_JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_ip_export_audits_project", "project_id", "created_at"),
        Index("ix_ip_export_audits_org_created", "org_id", "created_at"),
    )
