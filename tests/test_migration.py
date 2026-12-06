"""Alembic 迁移文件：三张表、索引、外键与检查约束都在。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MIGRATION = REPO_ROOT / "migrations" / "versions" / "0001_ip_export.py"
SOURCE = MIGRATION.read_text(encoding="utf-8")


def test_migration_file_creates_three_tables():
    for table in ("ip_projects", "ip_outputs", "ip_export_audits"):
        assert f'"{table}"' in SOURCE
    assert SOURCE.count("op.create_table(") == 3
    assert SOURCE.count("op.drop_table(") == 3


def test_migration_declares_constraints_and_indexes():
    assert "uq_ip_projects_org_short_id" in SOURCE
    assert "uq_ip_outputs_project_kind_pos" in SOURCE
    assert "ck_ip_outputs_review_status" in SOURCE
    assert "ix_ip_outputs_project_kind" in SOURCE
    assert "ix_ip_export_audits_project" in SOURCE
    assert 'ondelete="CASCADE"' in SOURCE


def test_migration_module_imports_and_has_revision_ids():
    spec = importlib.util.spec_from_file_location("ip_migration_0001", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert module.revision == "0001_ip_export"
    assert module.down_revision is None
    assert callable(module.upgrade)
    assert callable(module.downgrade)


def test_alembic_env_reads_url_from_environment():
    env_source = (REPO_ROOT / "migrations" / "env.py").read_text(encoding="utf-8")
    assert "get_settings().db_url" in env_source
    assert "os.environ" not in env_source  # 只经 config 读环境变量，不在这里重复读
