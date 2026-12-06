"""Markdown 发布稿渲染：标题、简介、嘉宾介绍、本期要点、章节时间轴、入选金句。

只渲染 bundle 里存在的部分（发布稿可能只批了其中几节），缺失的节不生成标题，
避免买家看到空小节。
"""

from __future__ import annotations

from app.ip.export.meta import ExportMeta, format_clock
from app.ip.export.sections import SectionBundle


def _escape_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(bundle: SectionBundle, meta: ExportMeta) -> str:
    lines: list[str] = []
    title = bundle.title or "未命名节目"
    lines.append(f"# {title}")
    lines.append("")
    lines.append(
        f"> 项目短 ID `{meta.project_short_id}` · 导出格式 `{meta.export_format}` · "
        f"导出时间 {meta.moment_text}（{meta.timezone}）"
    )
    lines.append("")

    if bundle.summary:
        lines += ["## 简介", "", bundle.summary, ""]

    if bundle.guest:
        guest = bundle.guest
        lines.append("## 嘉宾介绍")
        lines.append("")
        heading = f"**{guest.name}**"
        if guest.title:
            heading += f"（{guest.title}）"
        lines.append(heading)
        lines.append("")
        if guest.bio:
            lines += [guest.bio, ""]

    if bundle.highlights:
        lines.append("## 本期要点")
        lines.append("")
        for index, item in enumerate(bundle.highlights, start=1):
            lines.append(f"{index}. {item}")
        lines.append("")

    if bundle.chapters:
        lines += ["## 章节时间轴", "", "| 时间 | 章节 | 摘要 |", "| --- | --- | --- |"]
        for chapter in bundle.chapters:
            lines.append(
                f"| {format_clock(chapter.start_ms)} | {_escape_cell(chapter.title)} | "
                f"{_escape_cell(chapter.summary)} |"
            )
        lines.append("")

    if bundle.quotes:
        lines.append("## 入选金句")
        lines.append("")
        for quote in bundle.quotes:
            suffix = f"（{format_clock(quote.at_ms)}）" if quote.at_ms is not None else ""
            lines.append(f"> 「{quote.text}」{suffix}")
            lines.append("")

    lines += [
        "---",
        "",
        f"导出编号 `{meta.audit_id}` · 操作人 `{meta.operator_id}` · "
        f"由会员空间平台 IP 内容助手生成（虚构数据，不含任何真实个人信息）",
        "",
    ]
    return "\n".join(lines)
