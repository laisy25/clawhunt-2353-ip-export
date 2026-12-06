"""交付样例文件自检：samples/ 下 md/docx/srt 三份文件必须能被对应工具打开且合规。"""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document

import verify_samples

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLES = REPO_ROOT / "samples"


def test_sample_manifest_lists_three_formats():
    manifest = json.loads((SAMPLES / "manifest.json").read_text(encoding="utf-8"))
    assert [entry["format"] for entry in manifest["files"]] == ["md", "docx", "srt"]
    for entry in manifest["files"]:
        assert (SAMPLES / entry["file"]).stat().st_size == entry["bytes"]
    assert manifest["note"].startswith("全部为虚构")


def test_sample_files_pass_verification_script():
    assert verify_samples.check_manifest() == 0
    assert verify_samples.check_markdown(SAMPLES / "ip-7f3c9a21-20261206.md") == 0
    assert verify_samples.check_docx(SAMPLES / "ip-7f3c9a21-20261206.docx") == 0
    assert verify_samples.check_srt_zip(SAMPLES / "ip-7f3c9a21-20261206.srt.zip") == 0


def test_sample_docx_opens_and_has_six_sections():
    document = Document(str(SAMPLES / "ip-7f3c9a21-20261206.docx"))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    for heading in ("简介", "嘉宾介绍", "本期要点", "章节时间轴", "入选金句"):
        assert heading in text
    assert document.tables, "docx 样例应含时间轴表格"
    assert len(document.tables[0].rows) == 6


def test_sample_srt_zip_contains_one_file_per_clip():
    import zipfile

    with zipfile.ZipFile(SAMPLES / "ip-7f3c9a21-20261206.srt.zip") as archive:
        names = [name for name in archive.namelist() if name.endswith(".srt")]
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
    assert len(names) == 3
    assert len(manifest["clips"]) == 3
    assert manifest["clips"][1]["first_ms"] == 0  # 第二条切片从 12:30 起，仍从 0 起算
