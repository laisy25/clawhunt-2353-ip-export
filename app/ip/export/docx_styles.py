"""docx 样式模板：固定标题/正文/表格/引文样式，模板文件由 tools/make_docx_template.py 生成。

样式规格是一张表（STYLE_SPEC），模板 docx、导出时缺模板的回退路径、以及测试里的
断言都读同一张表，避免"模板改了代码没改"。中文字体必须同时设置 ascii/hAnsi 与
eastAsia，否则 Word 会退回默认宋体。
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

#: 样式名 → 规格。size 单位 pt；color 为 6 位十六进制（不含 #）
STYLE_SPEC: dict[str, dict] = {
    "IPTitle": {
        "size": 22,
        "bold": True,
        "color": "1F3864",
        "font": "微软雅黑",
        "space_before": 0,
        "space_after": 12,
        "line_spacing": 1.2,
        "outline": 0,
    },
    "IPMeta": {
        "size": 9,
        "color": "7F7F7F",
        "font": "微软雅黑",
        "space_before": 0,
        "space_after": 18,
        "line_spacing": 1.0,
    },
    "IPHeading": {
        "size": 14,
        "bold": True,
        "color": "1F3864",
        "font": "微软雅黑",
        "space_before": 12,
        "space_after": 6,
        "line_spacing": 1.2,
        "keep_with_next": True,
        "outline": 1,
    },
    "IPBody": {
        "size": 10.5,
        "font": "宋体",
        "space_before": 0,
        "space_after": 4,
        "line_spacing": 1.5,
    },
    "IPBullet": {
        "size": 10.5,
        "font": "宋体",
        "space_before": 0,
        "space_after": 3,
        "line_spacing": 1.5,
    },
    "IPQuote": {
        "size": 10.5,
        "italic": True,
        "color": "404040",
        "font": "宋体",
        "space_before": 6,
        "space_after": 2,
        "line_spacing": 1.5,
        "left_indent_cm": 0.75,
    },
    "IPCaption": {
        "size": 9,
        "color": "7F7F7F",
        "font": "微软雅黑",
        "space_before": 0,
        "space_after": 10,
        "line_spacing": 1.0,
    },
    "IPTableHeader": {
        "size": 10,
        "bold": True,
        "color": "FFFFFF",
        "font": "微软雅黑",
        "space_before": 0,
        "space_after": 0,
        "line_spacing": 1.0,
    },
    "IPTableBody": {
        "size": 10,
        "font": "宋体",
        "space_before": 0,
        "space_after": 0,
        "line_spacing": 1.2,
    },
}

BODY_TEXT_STYLES = ("IPBody", "IPBullet", "IPQuote", "IPTableBody")


def _apply_east_asia(style, font_name: str) -> None:
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font_name)


def _apply_outline(style, level: int) -> None:
    ppr = style.element.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), str(level))
    ppr.append(outline)


def _get_or_add_paragraph_style(document, name: str):
    existing = {style.name for style in document.styles}
    if name in existing:
        style = document.styles[name]
        if style.type != WD_STYLE_TYPE.PARAGRAPH:
            raise ValueError(f"样式 {name} 已存在但不是段落样式，模板被改坏了")
        return style
    return document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)


def ensure_styles(document) -> None:
    """把 STYLE_SPEC 落到文档上；已存在的同名样式按规格覆盖属性（幂等）。"""
    for name, spec in STYLE_SPEC.items():
        style = _get_or_add_paragraph_style(document, name)
        style.base_style = document.styles["Normal"]
        style.quick_style = True
        font = style.font
        font.size = Pt(spec["size"])
        font.bold = bool(spec.get("bold", False))
        font.italic = bool(spec.get("italic", False))
        font.name = spec["font"]
        if spec.get("color"):
            font.color.rgb = RGBColor.from_string(spec["color"])
        _apply_east_asia(style, spec["font"])
        paragraph = style.paragraph_format
        paragraph.space_before = Pt(spec.get("space_before", 0))
        paragraph.space_after = Pt(spec.get("space_after", 0))
        paragraph.line_spacing = spec.get("line_spacing", 1.0)
        paragraph.keep_with_next = bool(spec.get("keep_with_next", False))
        if "left_indent_cm" in spec:
            paragraph.left_indent = Cm(spec["left_indent_cm"])
        if "outline" in spec:
            _apply_outline(style, int(spec["outline"]))


def build_template(path: Path) -> Path:
    """生成样式模板 docx（只有样式定义 + 一行说明，正文由导出时清空）。"""
    document = Document()
    ensure_styles(document)
    para = document.add_paragraph("IP 发布稿样式模板：本文件只提供样式定义，导出时正文会被清空。", style="IPMeta")
    para = document.add_paragraph("节目标题", style="IPTitle")
    para = document.add_paragraph("样式示例，不属于任何真实项目。", style="IPBody")
    document.core_properties.title = "IP 发布稿导出样式模板"
    document.core_properties.author = "会员空间平台 IP 内容助手"
    document.core_properties.comments = "虚构样例，样式固定：标题 22pt 微软雅黑，正文 10.5pt 宋体 1.5 倍行距。"
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))
    return path
