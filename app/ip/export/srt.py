"""SRT 字幕：每条切片一个 .srt，打包成 zip；时间码相对切片起点，首条固定 00:00:00,000。

时间码归一化规则（全部由 normalize_cues 一处实现，导出与测试共用）：
1. 丢掉没有文字的 cue；
2. 锚点 = 该切片第一条有效 cue 的绝对起点，于是首条字幕落在 00:00:00,000
   （切片入点前的前导静音被裁掉，字幕与画面的相对关系保持不变）；
3. 按起点排序后逐条推进：起点不得早于上一条结束时间（重叠即后推），
   结束不晚于起点时补足最小停留 600ms，保证严格单调递增且每条 end > start；
4. 切片没有可用 cue 时，用切片标题生成一条覆盖整个切片的字幕，保证"每条切片都有文件"。

切片结束时间是包在文件里给剪辑对轴的，不写进 SRT（SRT 不需要，写进去播放器会报警）。
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field

from app.ip.export.meta import ExportMeta
from app.ip.export.sections import Clip, Cue

DEFAULT_MIN_CUE_MS = 600
_SLUG_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class SubtitleFile:
    name: str
    clip_id: str
    title: str
    cue_count: int
    content: str
    first_ms: int
    last_ms: int


@dataclass
class SrtArchive:
    content: bytes
    files: list[SubtitleFile] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)


def format_timestamp(ms: int) -> str:
    """SRT 时间码：HH:MM:SS,mmm。"""
    ms = max(0, int(ms))
    hours, rest = divmod(ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def normalize_cues(clip: Clip) -> list[Cue]:
    usable = [cue for cue in clip.cues if cue.text.strip()]
    if not usable:
        duration = max(clip.end_ms - clip.start_ms, DEFAULT_MIN_CUE_MS)
        return [Cue(start_ms=0, end_ms=duration, text=clip.title.strip() or "（无字幕）")]

    anchor = min(cue.start_ms for cue in usable)
    normalized: list[Cue] = []
    previous_end = 0
    for cue in sorted(usable, key=lambda c: (c.start_ms, c.end_ms)):
        start = max(0, cue.start_ms - anchor)
        end = max(0, cue.end_ms - anchor)
        if start < previous_end:
            start = previous_end
        if end <= start:
            end = start + DEFAULT_MIN_CUE_MS
        normalized.append(Cue(start_ms=start, end_ms=end, text=" ".join(cue.text.split())))
        previous_end = end
    return normalized


def render_srt(cues: list[Cue]) -> str:
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        blocks.append(
            f"{index}\n{format_timestamp(cue.start_ms)} --> {format_timestamp(cue.end_ms)}\n{cue.text}"
        )
    return "\n\n".join(blocks) + "\n"


def _slug(title: str, fallback: str) -> str:
    slug = _SLUG_RE.sub("-", title.lower()).strip("-")
    slug = slug[:24].strip("-")
    return slug or fallback


def build_subtitle_files(clips: list[Clip]) -> list[SubtitleFile]:
    files: list[SubtitleFile] = []
    for index, clip in enumerate(clips, start=1):
        cues = normalize_cues(clip)
        name = f"{index:02d}-{_slug(clip.title, f'clip-{index:02d}')}.srt"
        files.append(
            SubtitleFile(
                name=name,
                clip_id=str(clip.output_id),
                title=clip.title,
                cue_count=len(cues),
                content=render_srt(cues),
                first_ms=cues[0].start_ms,
                last_ms=cues[-1].end_ms,
            )
        )
    return files


def build_archive(clips: list[Clip], meta: ExportMeta) -> SrtArchive:
    files = build_subtitle_files(clips)
    buffer = io.BytesIO()
    manifest = {
        "project_short_id": meta.project_short_id,
        "format": "srt",
        "exported_at": meta.exported_at.isoformat(),
        "timezone": meta.timezone,
        "audit_id": str(meta.audit_id),
        "timecode_policy": "relative_to_clip_start_zero_based",
        "clips": [
            {
                "file": item.name,
                "clip_id": item.clip_id,
                "title": item.title,
                "cue_count": item.cue_count,
                "first_ms": item.first_ms,
                "last_ms": item.last_ms,
            }
            for item in files
        ],
    }
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in files:
            archive.writestr(item.name, item.content.encode("utf-8"))
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return SrtArchive(content=buffer.getvalue(), files=files, manifest=manifest)
