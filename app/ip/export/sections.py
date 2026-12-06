"""把数据库里的产出整理成渲染用的视图对象。

一个项目里同一种小节各取 position 最小的一条（唯一约束保证同 kind+position 不重复）；
切片（kind=clip）按 position 全取，顺序即发布顺序。
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.core.models import IpOutput

SECTION_KINDS: tuple[str, ...] = ("title", "summary", "guest_intro", "highlights", "timeline", "quotes")
CLIP_KIND = "clip"


class ContentError(ValueError):
    """产出内容结构不符合约定，导出拒绝。"""


@dataclass(frozen=True)
class Chapter:
    start_ms: int
    title: str
    summary: str = ""


@dataclass(frozen=True)
class Quote:
    text: str
    at_ms: int | None = None


@dataclass(frozen=True)
class GuestIntro:
    name: str
    title: str = ""
    bio: str = ""


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class Clip:
    output_id: uuid.UUID
    position: int
    title: str
    start_ms: int
    end_ms: int
    cues: tuple[Cue, ...]


@dataclass
class SectionBundle:
    title: str | None = None
    summary: str | None = None
    guest: GuestIntro | None = None
    highlights: list[str] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    quotes: list[Quote] = field(default_factory=list)
    clips: list[Clip] = field(default_factory=list)
    output_ids: list[str] = field(default_factory=list)

    @property
    def has_document_sections(self) -> bool:
        return any(
            [
                self.title,
                self.summary,
                self.guest,
                self.highlights,
                self.chapters,
                self.quotes,
            ]
        )


def _require_mapping(content: object, kind: str) -> dict:
    if not isinstance(content, dict):
        raise ContentError(f"{kind} 的 content 必须是对象")
    return content


def _text(mapping: dict, key: str, kind: str, *, required: bool = True) -> str:
    value = mapping.get(key)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            raise ContentError(f"{kind}.{key} 不能为空")
        return ""
    if not isinstance(value, str):
        raise ContentError(f"{kind}.{key} 必须是字符串")
    return value.strip()


def _ms(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContentError(f"{field_name} 必须是毫秒整数")
    if value < 0:
        raise ContentError(f"{field_name} 不能为负")
    return int(value)


def _parse_chapters(content: dict) -> list[Chapter]:
    raw = content.get("chapters")
    if raw is None:
        raise ContentError("timeline.chapters 不能为空")
    if not isinstance(raw, list) or not raw:
        raise ContentError("timeline.chapters 必须是非空数组")
    chapters: list[Chapter] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ContentError(f"timeline.chapters[{index}] 必须是对象")
        chapters.append(
            Chapter(
                start_ms=_ms(item.get("start_ms"), f"timeline.chapters[{index}].start_ms"),
                title=_text(item, "title", f"timeline.chapters[{index}]"),
                summary=_text(item, "summary", f"timeline.chapters[{index}]", required=False),
            )
        )
    return sorted(chapters, key=lambda c: c.start_ms)


def _parse_quotes(content: dict) -> list[Quote]:
    raw = content.get("items")
    if not isinstance(raw, list) or not raw:
        raise ContentError("quotes.items 必须是非空数组")
    quotes: list[Quote] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            quotes.append(Quote(text=item.strip()))
            continue
        if not isinstance(item, dict):
            raise ContentError(f"quotes.items[{index}] 必须是字符串或对象")
        at = item.get("at_ms")
        quotes.append(
            Quote(
                text=_text(item, "text", f"quotes.items[{index}]"),
                at_ms=None if at is None else _ms(at, f"quotes.items[{index}].at_ms"),
            )
        )
    return quotes


def _parse_guest(content: dict) -> GuestIntro:
    return GuestIntro(
        name=_text(content, "name", "guest_intro"),
        title=_text(content, "title", "guest_intro", required=False),
        bio=_text(content, "bio", "guest_intro", required=False),
    )


def _parse_highlights(content: dict) -> list[str]:
    raw = content.get("items")
    if not isinstance(raw, list) or not raw:
        raise ContentError("highlights.items 必须是非空数组")
    items: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, str) or item.strip() == "":
            raise ContentError(f"highlights.items[{index}] 必须是非空字符串")
        items.append(item.strip())
    return items


def _parse_clip(output: IpOutput) -> Clip:
    content = _require_mapping(output.content, "clip")
    raw_cues = content.get("cues", [])
    if not isinstance(raw_cues, list):
        raise ContentError("clip.cues 必须是数组")
    cues: list[Cue] = []
    for index, item in enumerate(raw_cues):
        if not isinstance(item, dict):
            raise ContentError(f"clip.cues[{index}] 必须是对象")
        texture = _text(item, "text", f"clip.cues[{index}]", required=False)
        cues.append(
            Cue(
                start_ms=_ms(item.get("start_ms"), f"clip.cues[{index}].start_ms"),
                end_ms=_ms(item.get("end_ms"), f"clip.cues[{index}].end_ms"),
                text=texture,
            )
        )
    start_ms = _ms(content.get("start_ms", 0), "clip.start_ms")
    end_ms = _ms(content.get("end_ms", 0), "clip.end_ms")
    if end_ms and end_ms <= start_ms:
        raise ContentError("clip.end_ms 必须大于 clip.start_ms")
    return Clip(
        output_id=output.id,
        position=output.position,
        title=_text(content, "title", "clip"),
        start_ms=start_ms,
        end_ms=end_ms,
        cues=tuple(cues),
    )


def pick_sections(outputs: Sequence[IpOutput]) -> dict[str, IpOutput]:
    """同一 kind 取 position 最小的一条。"""
    picked: dict[str, IpOutput] = {}
    for output in sorted(outputs, key=lambda o: (o.position, str(o.id))):
        picked.setdefault(output.kind, output)
    return picked


def build_bundle(outputs: Sequence[IpOutput]) -> SectionBundle:
    picked = pick_sections(outputs)
    bundle = SectionBundle(output_ids=[str(o.id) for o in outputs])
    for kind, output in picked.items():
        content = _require_mapping(output.content, kind)
        if kind == "title":
            bundle.title = _text(content, "text", "title")
        elif kind == "summary":
            bundle.summary = _text(content, "text", "summary")
        elif kind == "guest_intro":
            bundle.guest = _parse_guest(content)
        elif kind == "highlights":
            bundle.highlights = _parse_highlights(content)
        elif kind == "timeline":
            bundle.chapters = _parse_chapters(content)
        elif kind == "quotes":
            bundle.quotes = _parse_quotes(content)
        elif kind == CLIP_KIND:
            continue  # 切片在下面按 position 全量处理
        else:
            continue  # 未来新增的产出种类不进入发布稿，避免本单被上游扩展拖挂
    clips = [o for o in outputs if o.kind == CLIP_KIND]
    bundle.clips = [_parse_clip(o) for o in sorted(clips, key=lambda o: (o.position, str(o.id)))]
    return bundle


def iter_bundle_outputs(outputs: Iterable[IpOutput]) -> list[tuple[str, str, object]]:
    """给占位符扫描用：[(output_id, kind, content)]，含全部切片。"""
    return [(str(o.id), o.kind, o.content) for o in outputs]
