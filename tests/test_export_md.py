"""Markdown 导出与接口边界（200/401/400/404/422）。"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.main import create_app

DATE_RE = re.compile(r"^ip-7f3c9a21-(\d{8})\.md$")
MISSING_PROJECT_ID = uuid.UUID("55555555-5555-4555-8555-555555555555")
OTHER_ORG_ID = uuid.UUID("99999999-9999-4999-8999-999999999999")


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_markdown_export_contains_all_six_sections(client, headers, seed, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "md"}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/markdown")
    body = response.content.decode("utf-8")
    assert body.startswith("# 虚构节目：把本地化拆成三件事")

    expected_fragments = [
        "## 简介",
        "这是一段虚构的节目简介",
        "## 嘉宾介绍",
        "**虚构嘉宾**",
        "（星屿品牌咨询 联合创始人）",
        "虚构嘉宾简介：八年东南亚渠道与内容经验。",
        "## 本期要点",
        "1. 要点一：单国打法",
        "2. 要点二：账期优先",
        "3. 要点三：合规先于增长",
        "## 章节时间轴",
        "| 时间 | 章节 | 摘要 |",
        "| 00:00:00 | 开场 | 为什么先做单国 |",
        "| 00:01:05 | 渠道 | 账期与退换货 |",
        "| 00:12:30 | 内容 | 一个选题三种剪法 |",
        "## 入选金句",
        "「把一个国家当成一个省来做」（00:00:01）",
        "「本地化不是翻译」",
    ]
    for fragment in expected_fragments:
        assert fragment in body, f"Markdown 缺少片段: {fragment}"

    assert response.headers["X-Export-Outputs"] == "8"  # 6 个小节 + 2 条切片
    assert response.headers["X-Export-Audit-Id"] in body


def test_markdown_filename_and_headers_follow_convention(client, headers, seed, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "md"}, headers=headers)
    filename = response.headers["X-Export-Filename"]
    match = DATE_RE.match(filename)
    assert match, filename
    exported_day = datetime.strptime(match.group(1), "%Y%m%d").date()
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    assert abs((today - exported_day).days) <= 1
    assert response.headers["content-disposition"] == f'attachment; filename="{filename}"'
    assert response.headers["cache-control"] == "no-store"


def test_only_existing_sections_are_rendered(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        sections={"title": {"text": "只有标题和简介"}, "summary": {"text": "简介正文。"}},
        clips=[],
    )
    response = client.get(export_url(seed.project_id), params={"format": "md"}, headers=headers)
    assert response.status_code == 200, response.text
    body = response.content.decode("utf-8")
    assert "## 简介" in body
    assert "## 嘉宾介绍" not in body
    assert "## 章节时间轴" not in body
    assert response.headers["X-Export-Outputs"] == "2"


def test_unknown_project_returns_404(client, headers, export_url):
    response = client.get(export_url(MISSING_PROJECT_ID), params={"format": "md"}, headers=headers)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project_not_found"


def test_cross_org_project_returns_404(client, headers, seed, export_url):
    foreign_headers = dict(headers, **{"X-Org-Id": str(OTHER_ORG_ID)})
    response = client.get(export_url(seed.project_id), params={"format": "md"},
                          headers=foreign_headers)
    assert response.status_code == 404


def test_soft_deleted_project_returns_404(client, headers, seed, export_url):
    seed.soft_delete_project()
    response = client.get(export_url(seed.project_id), params={"format": "md"}, headers=headers)
    assert response.status_code == 404


def test_missing_operator_context_returns_401(client, seed, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "md"})
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "missing_operator_context"


def test_invalid_org_uuid_returns_400(client, headers, seed, export_url):
    broken = dict(headers, **{"X-Org-Id": "not-a-uuid"})
    response = client.get(export_url(seed.project_id), params={"format": "md"}, headers=broken)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_operator_context"


def test_unsupported_format_is_rejected(client, headers, seed, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "pdf"}, headers=headers)
    assert response.status_code == 422


def test_site_mismatch_returns_404(client, headers, seed, export_url):
    other_site = dict(headers, **{"X-Site-Id": str(uuid.uuid4())})
    response = client.get(export_url(seed.project_id), params={"format": "md"},
                          headers=other_site)
    assert response.status_code == 404


def test_app_without_auto_create_still_serves_healthz(settings, engine):
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
