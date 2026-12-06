"""docx 渲染：加载样式模板 → 清空模板正文 → 按固定样式写入六节内容。

空小节不生成标题；时间轴用三列表格（时间/章节/摘要），表头深蓝底白字，
表格四边细边框手写（不依赖模板里是否有 Table Grid 样式）。
"""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm

from app.ip.export.docx_styles import ensure_styles
from app.ip.export.meta import ExportMeta, format_clock
from app.ip.export.sections import SectionBundle

TABLE_HEADER_FILL = "2F5597"
TABLE_BORDER_COLOR = "BFBFBF"


def clear_body(document) -> None:
    body = document.element.body
    for child in list(body):
        if child.tag == qn("w:sectPr"):
            continue
        body.remove(child)


def load_document(template_path: str | Path) -> Document:
    path = Path(template_path)
    document = Document(str(path)) if path.exists() else Document()
    clear_body(document)
    ensure_styles(document)
    return document


def _shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def _set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), TABLE_BORDER_COLOR)
        borders.append(element)
    tbl_pr.append(borders)


def _add_heading(document, text: str) -> None:
    document.add_paragraph(text, style="IPHeading")


def _add_body(document, text: str):
    return document.add_paragraph(text, style="IPBody")


def _add_timeline_table(document, bundle: SectionBundle) -> None:
    table = document.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)
    widths = (Cm(2.6), Cm(4.4), Cm(8.6))
    headers = ("时间", "章节", "摘要")
    for index, (cell, text, width) in enumerate(zip(table.rows[0].cells, headers, widths)):
        cell.width = width
        paragraph = cell.paragraphs[0]
        paragraph.style = document.styles["IPTableHeader"]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.add_run(text)
        _shade_cell(cell, TABLE_HEADER_FILL)
    for chapter in bundle.chapters:
        row = table.add_row()
        values = (format_clock(chapter.start_ms), chapter.title, chapter.summary)
        for cell, text, width in zip(row.cells, values, widths):
            cell.width = width
            paragraph = cell.paragraphs[0]
            paragraph.style = document.styles["IPTableBody"]
            paragraph.add_run(text)
    document.add_paragraph("", style="IPCaption")


def render_docx(bundle: SectionBundle, meta: ExportMeta, template_path: str | Path) -> bytes:
    document = load_document(template_path)
    document.core_properties.title = bundle.title or "IP 发布稿"
    document.core_properties.author = "会员空间平台 IP 内容助手"
    document.core_properties.comments = f"导出编号 {meta.audit_id}，虚构样例数据"

    document.add_paragraph(bundle.title or "未命名节目", style="IPTitle")
    document.add_paragraph(
        f"项目短 ID {meta.project_short_id} · 导出时间 {meta.moment_text}（{meta.timezone}）"
        f" · 导出编号 {meta.audit_id}",
        style="IPMeta",
    )

    if bundle.summary:
        _add_heading(document, "简介")
        _add_body(document, bundle.summary)

    if bundle.guest:
        guest = bundle.guest
        _add_heading(document, "嘉宾介绍")
        paragraph = document.add_paragraph(style="IPBody")
        paragraph.add_run(guest.name).bold = True
        if guest.title:
            paragraph.add_run(f"（{guest.title}）")
        if guest.bio:
            _add_body(document, guest.bio)

    if bundle.highlights:
        _add_heading(document, "本期要点")
        for index, item in enumerate(bundle.highlights, start=1):
            document.add_paragraph(f"{index}. {item}", style="IPBullet")

    if bundle.chapters:
        _add_heading(document, "章节时间轴")
        _add_timeline_table(document, bundle)

    if bundle.quotes:
        _add_heading(document, "入选金句")
        for quote in bundle.quotes:
            document.add_paragraph(f"「{quote.text}」", style="IPQuote")
            if quote.at_ms is not None:
                document.add_paragraph(format_clock(quote.at_ms), style="IPCaption")

    document.add_paragraph(
        f"由会员空间平台 IP 内容助手生成，导出编号 {meta.audit_id}，"
        f"操作人 {meta.operator_id}；本文件为虚构样例数据，不含真实个人信息。",
        style="IPCaption",
    )

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
