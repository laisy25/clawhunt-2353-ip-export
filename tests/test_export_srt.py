"""验收第 2 条：SRT 每条切片一个文件、打包成 zip、时间码从 00:00:00,000 起单调递增。"""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from validate_srt import check_srt, parse_srt


def _export(client, seed, headers, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "srt"}, headers=headers)
    assert response.status_code == 200, response.text
    return response


def _entries(response):
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        files = {name: archive.read(name) for name in sorted(names) if name.endswith(".srt")}
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
    return files, names, manifest


def test_srt_export_is_zip_with_one_file_per_clip(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["X-Export-Filename"].endswith(".srt.zip")
    files, names, manifest = _entries(response)
    assert len(files) == 2
    assert "manifest.json" in names
    assert response.headers["X-Export-Outputs"] == "8"


def test_every_srt_starts_at_zero_and_is_monotonic(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    for name, raw in files.items():
        ok, errors, cues = check_srt(name, raw)
        assert ok, errors
        assert cues[0]["start"] == 0, name
        assert all(cue["end"] > cue["start"] for cue in cues)
        assert all(
            cues[index]["start"] >= cues[index - 1]["end"] for index in range(1, len(cues))
        )


def test_timecodes_are_relative_to_clip_start(client, headers, seed, export_url):
    """第二条切片在 10 分钟处，它的字幕必须从 0 开始。"""
    response = _export(client, seed, headers, export_url)
    files, names, manifest = _entries(response)
    second = manifest["clips"][1]
    raw = files[second["file"]].decode("utf-8")
    cues = parse_srt(raw)
    assert cues[0]["start"] == 0
    # 600000 -> 0，603500 -> 3500
    assert [cue["start"] for cue in cues] == [0, 3500]


def test_leading_silence_inside_clip_is_trimmed_to_zero(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        clips=[
            {
                "title": "leading silence",
                "start_ms": 0,
                "end_ms": 20_000,
                "cues": [
                    {"start_ms": 3_000, "end_ms": 5_000, "text": "第一句"},
                    {"start_ms": 5_000, "end_ms": 7_000, "text": "第二句"},
                ],
            }
        ]
    )
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    cues = parse_srt(next(iter(files.values())).decode("utf-8"))
    assert [(cue["start"], cue["end"]) for cue in cues] == [(0, 2000), (2000, 4000)]


def test_overlapping_cues_are_pushed_forward(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        clips=[
            {
                "title": "overlap",
                "start_ms": 0,
                "end_ms": 20_000,
                "cues": [
                    {"start_ms": 0, "end_ms": 5_000, "text": "第一条很长"},
                    {"start_ms": 3_000, "end_ms": 6_000, "text": "第二条压上来了"},
                ],
            }
        ]
    )
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    cues = parse_srt(next(iter(files.values())).decode("utf-8"))
    assert [(cue["start"], cue["end"]) for cue in cues] == [(0, 5000), (5000, 6000)]


def test_zero_length_cue_is_extended(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        clips=[
            {
                "title": "zero length",
                "start_ms": 0,
                "end_ms": 10_000,
                "cues": [{"start_ms": 1_000, "end_ms": 1_000, "text": "零时长"}],
            }
        ]
    )
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    cues = parse_srt(next(iter(files.values())).decode("utf-8"))
    assert cues[0]["start"] == 0
    assert cues[0]["end"] == 600  # DEFAULT_MIN_CUE_MS


def test_clip_without_cues_falls_back_to_title_cue(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        clips=[{"title": "无字幕切片", "start_ms": 0, "end_ms": 8_000, "cues": []}]
    )
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    cues = parse_srt(next(iter(files.values())).decode("utf-8"))
    assert len(cues) == 1
    assert cues[0]["start"] == 0
    assert cues[0]["end"] == 8_000
    assert cues[0]["text"] == "无字幕切片"


def test_empty_text_cues_are_dropped(client, headers, seed_factory, export_url):
    seed = seed_factory.create(
        clips=[
            {
                "title": "blank cue",
                "start_ms": 0,
                "end_ms": 10_000,
                "cues": [
                    {"start_ms": 0, "end_ms": 1_000, "text": "   "},
                    {"start_ms": 1_000, "end_ms": 3_000, "text": "有效字幕"},
                ],
            }
        ]
    )
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    cues = parse_srt(next(iter(files.values())).decode("utf-8"))
    assert len(cues) == 1
    assert cues[0]["text"] == "有效字幕"
    assert cues[0]["start"] == 0


def test_manifest_matches_zip_and_is_utf8(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    files, names, manifest = _entries(response)
    assert manifest["timecode_policy"] == "relative_to_clip_start_zero_based"
    assert [item["file"] for item in manifest["clips"]] == sorted(files)
    assert all(item["cue_count"] >= 1 for item in manifest["clips"])
    for name, raw in files.items():
        assert not raw.startswith(b"\xef\xbb\xbf"), name
        raw.decode("utf-8")


def test_srt_filenames_are_ordered_and_unique(client, headers, seed, export_url):
    response = _export(client, seed, headers, export_url)
    files, _, _ = _entries(response)
    assert list(files) == ["01-clip-one.srt", "02-clip-two.srt"]


@pytest.mark.parametrize("export_format", ["md", "docx", "srt"])
def test_export_headers_carry_audit_and_filename(client, headers, seed, export_url, export_format):
    response = client.get(
        export_url(seed.project_id), params={"format": export_format}, headers=headers
    )
    assert response.status_code == 200
    assert response.headers["X-Export-Audit-Id"]
    assert response.headers["X-Export-Filename"].startswith("ip-7f3c9a21-")
