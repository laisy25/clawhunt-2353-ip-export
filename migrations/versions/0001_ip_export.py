"""IP 内容助手导出：三张表（项目 / 产出 / 导出审计）。

Revision ID: 0001_ip_export
Revises:
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_ip_export"
down_revision = None
branch_labels = None
depends_on = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ip_projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("short_id", sa.String(length=8), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("guest_name", sa.String(length=120), nullable=True),
        sa.Column("recorded_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status in ('active', 'archived')", name="ck_ip_projects_status"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "short_id", name="uq_ip_projects_org_short_id"),
    )
    op.create_index("ix_ip_projects_org_id", "ip_projects", ["org_id"])
    op.create_index("ix_ip_projects_org_deleted", "ip_projects", ["org_id", "deleted_at"])

    op.create_table(
        "ip_outputs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("review_status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column(
            "guest_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("content", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "review_status in ('draft', 'pending', 'approved', 'rejected')",
            name="ck_ip_outputs_review_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "kind", "position", name="uq_ip_outputs_project_kind_pos"),
    )
    op.create_index("ix_ip_outputs_org_id", "ip_outputs", ["org_id"])
    op.create_index("ix_ip_outputs_project_kind", "ip_outputs", ["project_id", "kind"])
    op.create_index("ix_ip_outputs_org_deleted", "ip_outputs", ["org_id", "deleted_at"])

    op.create_table(
        "ip_export_audits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("project_short_id", sa.String(length=8), nullable=True),
        sa.Column("operator_id", sa.Uuid(), nullable=True),
        sa.Column("export_format", sa.String(length=8), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(length=160), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detail", JSON_TYPE, nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ip_export_audits_org_id", "ip_export_audits", ["org_id"])
    op.create_index("ix_ip_export_audits_project", "ip_export_audits", ["project_id", "created_at"])
    op.create_index(
        "ix_ip_export_audits_org_created", "ip_export_audits", ["org_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_ip_export_audits_org_created", table_name="ip_export_audits")
    op.drop_index("ix_ip_export_audits_project", table_name="ip_export_audits")
    op.drop_index("ix_ip_export_audits_org_id", table_name="ip_export_audits")
    op.drop_table("ip_export_audits")

    op.drop_index("ix_ip_outputs_org_deleted", table_name="ip_outputs")
    op.drop_index("ix_ip_outputs_project_kind", table_name="ip_outputs")
    op.drop_index("ix_ip_outputs_org_id", table_name="ip_outputs")
    op.drop_table("ip_outputs")

    op.drop_index("ix_ip_projects_org_deleted", table_name="ip_projects")
    op.drop_index("ix_ip_projects_org_id", table_name="ip_projects")
    op.drop_table("ip_projects")
