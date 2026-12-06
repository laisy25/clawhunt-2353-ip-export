"""文件名规则：ip-{项目短 ID}-{yyyyMMdd}.{ext}，日期取导出时区。"""

from __future__ import annotations

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.ip.export.filename import FORMAT_EXT, build_filename
from app.ip.export.service import export_project

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
OPERATOR_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")


def test_extension_mapping_for_three_formats():
    moment = datetime(2026, 1, 2, 3, 4, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert build_filename("7f3c9a21", "md", moment) == "ip-7f3c9a21-20260102.md"
    assert build_filename("7f3c9a21", "docx", moment) == "ip-7f3c9a21-20260102.docx"
    assert build_filename("7f3c9a21", "srt", moment) == "ip-7f3c9a21-20260102.srt.zip"
    assert set(FORMAT_EXT) == {"md", "docx", "srt"}


def test_date_is_zero_padded():
    moment = datetime(2026, 11, 5, 23, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert build_filename("ab12cd34", "md", moment) == "ip-ab12cd34-20261105.md"


def test_export_uses_injected_clock(seed, session_factory, settings):
    session = session_factory()
    try:
        result = export_project(
            session,
            project_id=seed.project_id,
            export_format="md",
            org_id=ORG_ID,
            site_id=SITE_ID,
            operator_id=OPERATOR_ID,
            settings=settings,
            now=datetime(2026, 1, 2, 3, 4, tzinfo=ZoneInfo("Asia/Shanghai")),
        )
        session.commit()
    finally:
        session.close()
    assert result.file_name == "ip-7f3c9a21-20260102.md"
    assert "2026-01-02 03:04" in result.content.decode("utf-8")


def test_each_format_uses_matching_extension(seed, session_factory, settings):
    session = session_factory()
    moment = datetime(2026, 6, 7, 8, 9, tzinfo=ZoneInfo("Asia/Shanghai"))
    try:
        for export_format, extension in (("md", ".md"), ("docx", ".docx"), ("srt", ".srt.zip")):
            result = export_project(
                session,
                project_id=seed.project_id,
                export_format=export_format,
                org_id=ORG_ID,
                site_id=SITE_ID,
                operator_id=OPERATOR_ID,
                settings=settings,
                now=moment,
            )
            assert result.file_name == f"ip-7f3c9a21-20260607{extension}"
        session.commit()
    finally:
        session.close()


def test_unknown_format_raises_value_error():
    with pytest.raises(ValueError):
        build_filename("7f3c9a21", "pdf", datetime.now(ZoneInfo("Asia/Shanghai")))
