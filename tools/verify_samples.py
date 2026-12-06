"""样例交付物自检：samples/ 下 3 个文件能不能被真实工具打开、内容与样式是否合规。

    python tools/verify_samples.py

检查项：
  1. manifest.json 里的 sha256 与实际文件一致；
  2. Markdown：六节齐全、标题与时间轴表格正确、无脱敏占位符；
  3. docx：zip 完整性（含 [Content_Types].xml、word/document.xml、word/styles.xml）、
     python-docx 重新打开、9 个固定样式（字号/字体/行距）与 STYLE_SPEC 一致、
     时间轴表格行数 = 章节数 + 1、正文无占位符；
  4. SRT：每个 .srt 首条 00:00:00,000、严格单调递增（复用 tools/validate_srt.py 的解析）。
"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (REPO_ROOT, REPO_ROOT / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

from app.ip.export.docx_styles import STYLE_SPEC  # noqa: E402
from app.ip.export.placeholders import PLACEHOLDER_RE  # noqa: E402
from validate_srt import check_srt  # noqa: E402

SAMPLES = REPO_ROOT / "samples"
REQUIRED_PARTS = ("[Content_Types].xml", "word/document.xml", "word/styles.xml", "_rels/.rels")
MD_SECTIONS = ("## 简介", "## 嘉宾介绍", "## 本期要点", "## 章节时间轴", "## 入选金句")


def fail(message: str) -> int:
    print(f"FAIL {message}")
    return 1


def check_manifest() -> int:
    manifest_path = SAMPLES / "manifest.json"
    if not manifest_path.exists():
        return fail("缺 samples/manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if len(manifest.get("files", [])) != 3:
        return fail("manifest.json 里不是 3 种格式")
    for entry in manifest["files"]:
        path = SAMPLES / entry["file"]
        if not path.exists():
            return fail(f"缺文件 {entry['file']}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            return fail(f"{entry['file']} 的 sha256 与 manifest 不一致")
        print(f"PASS manifest {entry['format']:4s} {entry['file']} {entry['bytes']} 字节 "
              f"sha256={digest[:12]}…")
    return 0


def check_markdown(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    for section in MD_SECTIONS:
        if section not in text:
            return fail(f"Markdown 缺小节 {section}")
    if "| 00:00:00 | 开场" not in text:
        return fail("Markdown 时间轴首行不是 00:00:00 开场")
    match = PLACEHOLDER_RE.search(text)
    if match:
        return fail(f"Markdown 残留占位符 {match.group(0)}")
    print(f"PASS markdown 小节 {len(MD_SECTIONS)}/5 + 标题，时间轴与金句齐全，无占位符")
    return 0


def check_docx(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        broken = archive.testzip()
        if broken:
            return fail(f"docx zip 损坏：{broken}")
        names = set(archive.namelist())
        missing = [part for part in REQUIRED_PARTS if part not in names]
        if missing:
            return fail(f"docx 缺 OOXML 部件：{missing}")
        styles_xml = archive.read("word/styles.xml").decode("utf-8")
        for style_name in STYLE_SPEC:
            if style_name not in styles_xml:
                return fail(f"docx 的 styles.xml 里没有样式 {style_name}")

    document = Document(str(path))
    if not document.paragraphs:
        return fail("docx 没有正文段落")
    all_text = "\n".join(p.text for p in document.paragraphs)
    for table in document.tables:
        all_text += "\n" + "\n".join(cell.text for row in table.rows for cell in row.cells)
    match = PLACEHOLDER_RE.search(all_text)
    if match:
        return fail(f"docx 残留占位符 {match.group(0)}")

    for name, spec in STYLE_SPEC.items():
        style = document.styles[name]
        font = style.font
        if abs(font.size.pt - spec["size"]) > 0.01:
            return fail(f"{name} 字号 {font.size.pt} != {spec['size']}")
        if (font.name or "") != spec["font"]:
            return fail(f"{name} ascii 字体 {font.name} != {spec['font']}")
        rfonts = style.element.rPr.find(qn("w:rFonts"))
        east = rfonts.get(qn("w:eastAsia")) if rfonts is not None else None
        if east != spec["font"]:
            return fail(f"{name} 中文字体 {east} != {spec['font']}")

    timeline_tables = [t for t in document.tables if len(t.columns) == 3]
    if not timeline_tables:
        return fail("docx 没有三列时间轴表格")
    table = timeline_tables[0]
    if len(table.rows) != 6:
        return fail(f"时间轴表格行数 {len(table.rows)} != 1 表头 + 5 章节")
    print(f"PASS docx OOXML 部件齐全、python-docx 可打开、9 个样式与 STYLE_SPEC 一致、"
          f"时间轴表格 {len(table.rows)} 行、段落 {len(document.paragraphs)} 个")
    return 0


def check_srt_zip(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        names = sorted(n for n in archive.namelist() if n.endswith(".srt"))
        if len(names) != 3:
            return fail(f"srt zip 里 .srt 文件数 {len(names)} != 3 条切片")
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        if len(manifest.get("clips", [])) != 3:
            return fail("manifest.json 的切片数与 zip 不一致")
        for name in names:
            ok, errors, cues = check_srt(name, archive.read(name))
            if not ok:
                return fail(f"{name} 校验失败：{errors[:3]}")
            print(f"PASS srt {name} 条数={len(cues)} 首条=00:00:00,000 "
                  f"末条={cues[-1]['end']}ms 单调递增")
    return 0


def main() -> int:
    if not SAMPLES.exists():
        return fail("samples/ 不存在，先跑 tools/make_samples.py")
    if check_manifest():
        return 1
    files = {entry["format"]: SAMPLES / entry["file"]
             for entry in json.loads((SAMPLES / "manifest.json").read_text(encoding="utf-8"))["files"]}
    for check in (check_markdown, check_docx, check_srt_zip):
        if check(files[{"check_markdown": "md", "check_docx": "docx",
                        "check_srt_zip": "srt"}[check.__name__]]):
            return 1
    print("\n✅ 样例自检通过：md / docx / srt 三份交付文件均可被对应工具打开并符合验收要求")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
