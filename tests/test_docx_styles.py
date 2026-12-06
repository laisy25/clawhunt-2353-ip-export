"""docx 样式模板本身：9 个固定样式、规格表、幂等与缺模板回退。"""

from __future__ import annotations

from pathlib import Path

from docx import Document

from app.ip.export.docx_builder import load_document
from app.ip.export.docx_styles import STYLE_SPEC, ensure_styles

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "templates" / "ip_export_template.docx"


def test_template_file_is_present_and_valid_docx():
    assert TEMPLATE.exists(), "缺 templates/ip_export_template.docx，先跑 tools/make_docx_template.py"
    document = Document(str(TEMPLATE))
    names = {style.name for style in document.styles}
    assert set(STYLE_SPEC).issubset(names)


def test_template_carries_the_fixed_typography():
    document = Document(str(TEMPLATE))
    title = document.styles["IPTitle"]
    assert abs(title.font.size.pt - 22) < 0.01
    assert title.font.bold is True
    assert title.font.name == "微软雅黑"
    assert str(title.font.color.rgb) == "1F3864"

    body = document.styles["IPBody"]
    assert abs(body.font.size.pt - 10.5) < 0.01
    assert body.font.name == "宋体"
    assert abs(body.paragraph_format.line_spacing - 1.5) < 0.01

    heading = document.styles["IPHeading"]
    assert heading.paragraph_format.keep_with_next is True


def test_style_spec_has_nine_styles_and_expected_keys():
    assert len(STYLE_SPEC) == 9
    for name, spec in STYLE_SPEC.items():
        assert {"size", "font"} <= set(spec), name
        assert spec["size"] > 0


def test_ensure_styles_is_idempotent():
    document = Document()
    ensure_styles(document)
    first = len([style for style in document.styles if style.name.startswith("IP")])
    ensure_styles(document)
    second = len([style for style in document.styles if style.name.startswith("IP")])
    assert first == second == len(STYLE_SPEC)


def test_load_document_clears_template_body_but_keeps_styles(tmp_path):
    source = tmp_path / "with-body.docx"
    document = Document()
    ensure_styles(document)
    document.add_paragraph("模板里的示例正文")
    document.save(str(source))

    loaded = load_document(source)
    assert [paragraph.text for paragraph in loaded.paragraphs] == []
    assert set(STYLE_SPEC).issubset({style.name for style in loaded.styles})


def test_load_document_falls_back_to_blank_document(tmp_path):
    loaded = load_document(tmp_path / "does-not-exist.docx")
    assert set(STYLE_SPEC).issubset({style.name for style in loaded.styles})
    assert loaded.paragraphs == []
