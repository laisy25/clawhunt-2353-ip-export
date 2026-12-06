"""docx 导出：可被 python-docx/Word 打开、六节齐全、样式固定、无模板时回退可用。"""

from __future__ import annotations

import io
import zipfile
from dataclasses import replace
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from app.ip.export.docx_styles import STYLE_SPEC
from app.main import create_app


def _export(client, seed, headers, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "docx"}, headers=headers)
    assert response.status_code == 200, response.text
    return response


def _all_text(document) -> str:
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def test_docx_export_opens_and_has_all_sections(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert response.content[:2] == b"PK"
    assert response.headers["X-Export-Filename"].endswith(".docx")

    document = Document(io.BytesIO(response.content))
    text = _all_text(document)
    for fragment in (
        "虚构节目：把本地化拆成三件事",
        "## 简介".replace("## ", ""),
        "这是一段虚构的节目简介",
        "虚构嘉宾",
        "本期要点",
        "章节时间轴",
        "入选金句",
        "把一个国家当成一个省来做",
    ):
        assert fragment in text, f"docx 缺少内容: {fragment}"

    styles = [paragraph.style.name for paragraph in document.paragraphs]
    assert "IPTitle" in styles
    assert "IPHeading" in styles
    assert "IPBody" in styles
    assert "IPQuote" in styles


def test_docx_timeline_table_is_complete(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    document = Document(io.BytesIO(response.content))
    tables = [table for table in document.tables if len(table.columns) == 3]
    assert len(tables) == 1
    table = tables[0]
    assert len(table.rows) == 4  # 表头 + 3 章节
    cells = [[cell.text for cell in row.cells] for row in table.rows]
    assert cells[0] == ["时间", "章节", "摘要"]
    assert cells[1][0] == "00:00:00"
    assert cells[2][0] == "00:01:05"
    assert cells[3][0] == "00:12:30"


def test_docx_styles_match_fixed_spec(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    document = Document(io.BytesIO(response.content))
    for name, spec in STYLE_SPEC.items():
        style = document.styles[name]
        assert abs(style.font.size.pt - spec["size"]) < 0.01, name
        assert (style.font.name or "") == spec["font"], name
        assert bool(style.font.bold) == bool(spec.get("bold", False)), name
        assert abs(style.paragraph_format.line_spacing - spec.get("line_spacing", 1.0)) < 0.01


def test_docx_core_properties_are_anonymous(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    document = Document(io.BytesIO(response.content))
    assert document.core_properties.author == "会员空间平台 IP 内容助手"
    assert str(document.core_properties.comments).startswith("导出编号")
    assert "虚构" in document.core_properties.comments


def test_docx_has_no_placeholder_residue(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    document = Document(io.BytesIO(response.content))
    assert "[PHONE" not in _all_text(document)


def test_docx_falls_back_when_template_missing(settings, engine, seed, headers, export_url, tmp_path):
    fallback = replace(settings, docx_template=str(Path(tmp_path) / "missing-template.docx"))
    app = create_app(settings=fallback, engine=engine)
    with TestClient(app) as fallback_client:
        response = fallback_client.get(
            export_url(seed.project_id), params={"format": "docx"}, headers=headers
        )
    assert response.status_code == 200, response.text
    document = Document(io.BytesIO(response.content))
    assert "IPTitle" in {style.name for style in document.styles}
    assert "本期要点" in _all_text(document)


def test_docx_omits_sections_that_are_not_approved(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        sections={"title": {"text": "只有标题"}, "summary": {"text": "只有简介"}}, clips=[]
    )
    response = _export(client, seed, headers, export_url)
    document = Document(io.BytesIO(response.content))
    text = _all_text(document)
    assert "只有简介" in text
    assert "嘉宾介绍" not in text
    assert "章节时间轴" not in text


def test_docx_zip_parts_are_complete(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        names = set(archive.namelist())
        for part in ("[Content_Types].xml", "word/document.xml", "word/styles.xml", "_rels/.rels"):
            assert part in names
        assert b"IPTitle" in archive.read("word/styles.xml")
