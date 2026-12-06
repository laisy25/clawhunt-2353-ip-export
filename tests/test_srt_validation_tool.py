"""SRT 校验脚本本身：正例通过、负例必须被抓住（不是永远返回 0 的空脚本）。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from validate_srt import check_srt, main

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ZIP = REPO_ROOT / "samples" / "ip-7f3c9a21-20261206.srt.zip"


def _srt(*blocks: tuple[str, str, str]) -> bytes:
    chunks = [f"{index}\n{start} --> {end}\n{text}" for index, (start, end, text) in enumerate(blocks, 1)]
    return ("\n\n".join(chunks) + "\n").encode("utf-8")


def test_clean_srt_passes():
    ok, errors, cues = check_srt(
        "clean.srt", _srt(("00:00:00,000", "00:00:02,000", "第一句"), ("00:00:02,000", "00:00:04,000", "第二句"))
    )
    assert ok, errors
    assert len(cues) == 2


def test_non_zero_first_timecode_fails():
    ok, errors, _ = check_srt("late.srt", _srt(("00:00:01,000", "00:00:02,000", "起晚了")))
    assert not ok
    assert any("不是 0" in error for error in errors)


def test_overlap_fails():
    ok, errors, _ = check_srt(
        "overlap.srt",
        _srt(("00:00:00,000", "00:00:05,000", "长句"), ("00:00:03,000", "00:00:06,000", "压上来")),
    )
    assert not ok
    assert any("重叠" in error for error in errors)


def test_index_gap_fails():
    raw = "1\n00:00:00,000 --> 00:00:01,000\n一\n\n3\n00:00:01,000 --> 00:00:02,000\n三\n"
    ok, errors, _ = check_srt("gap.srt", raw.encode("utf-8"))
    assert not ok
    assert any("序号" in error for error in errors)


def test_zero_length_cue_fails():
    ok, errors, _ = check_srt("zero.srt", _srt(("00:00:00,000", "00:00:00,000", "零时长")))
    assert not ok
    assert any("end" in error for error in errors)


def test_empty_text_fails():
    ok, errors, _ = check_srt("empty.srt", _srt(("00:00:00,000", "00:00:01,000", " ")))
    assert not ok


def test_cli_passes_on_delivered_sample(capsys):
    assert SAMPLE_ZIP.exists()
    assert main([str(SAMPLE_ZIP)]) == 0
    output = capsys.readouterr().out
    assert "SRT 校验通过" in output
    assert output.count("PASS") == 3


def test_cli_fails_on_broken_zip(tmp_path, capsys):
    broken = tmp_path / "broken.srt.zip"
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("01-late.srt", _srt(("00:00:02,000", "00:00:03,000", "起晚了")))
    assert main([str(broken)]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_cli_fails_on_zip_without_srt(tmp_path, capsys):
    empty = tmp_path / "empty.srt.zip"
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("manifest.json", io.BytesIO(b"{}").read())
    assert main([str(empty)]) == 1


def test_cli_fails_on_missing_path(tmp_path, capsys):
    assert main([str(tmp_path / "nope.srt")]) == 1
    assert "不存在" in capsys.readouterr().out
