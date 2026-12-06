"""脱敏占位符扫描。

录制转写/脱敏链路上游会把手机号、姓名等替换成 [PHONE_1]、[NAME_2] 这类令牌；
发布稿里出现任何这类令牌都是事故（嘉宾信息没回填或脱敏表没替换干净）。
本模块的判定规则：

    方括号 + 全大写 ASCII 令牌，令牌由 A-Z/0-9 组成，可用下划线分段，允许末尾 _数字

    [PHONE_1]  [NAME]  [ID_CARD]  [ORDER_ID_3]   -> 命中
    [00:12:30]  [1]  [备注]  [Note]  [握手]      -> 不命中

命中即整单拒绝（422），响应里给出令牌、产出 id、字段路径；正文里确实需要
方括号大写文本时改用全角括号，避免与脱敏令牌混淆。
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

#: 占位符令牌本身最多 5 段，避免把很长的方括号文本误判
PLACEHOLDER_RE = re.compile(r"\[(?P<token>[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){0,4})\s*\]")

#: 单次响应最多回传的命中数，防止一份脏稿把响应撑爆
MAX_HITS = 50


@dataclass(frozen=True)
class PlaceholderHit:
    token: str
    output_id: str
    kind: str
    field: str


def iter_strings(value: object, path: str = "") -> Iterator[tuple[str, str]]:
    """递归取出 JSON 里的全部字符串，返回（字段路径, 文本）。"""
    if isinstance(value, str):
        yield path or "<root>", value
    elif isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            yield from iter_strings(child, child_path)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            yield from iter_strings(child, f"{path}[{index}]")


def scan_output(output_id: str, kind: str, content: object) -> list[PlaceholderHit]:
    hits: list[PlaceholderHit] = []
    for field, text in iter_strings(content):
        for match in PLACEHOLDER_RE.finditer(text):
            hits.append(
                PlaceholderHit(token=match.group(0), output_id=output_id, kind=kind, field=field)
            )
    return hits


def scan_outputs(outputs: list[tuple[str, str, object]]) -> list[PlaceholderHit]:
    """outputs: [(output_id, kind, content)]，按产出顺序扫描并去重。"""
    hits: list[PlaceholderHit] = []
    seen: set[tuple[str, str]] = set()
    for output_id, kind, content in outputs:
        for hit in scan_output(output_id, kind, content):
            key = (hit.output_id, hit.token)
            if key in seen:
                continue
            seen.add(key)
            hits.append(hit)
            if len(hits) >= MAX_HITS:
                return hits
    return hits
