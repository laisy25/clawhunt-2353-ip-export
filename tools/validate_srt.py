"""SRT 校验工具（验收第 2 条的脚本校验）：

    python tools/validate_srt.py samples/ip-7f3c9a21-20261206.srt.zip
    python tools/validate_srt.py samples/srt/01-*.srt

逐文件检查：
  1. 解码为 UTF-8 且无 BOM；
  2. 序号从 1 连续递增；
  3. 每条时间码形如 HH:MM:SS,mmm；
  4. 文件第一条起点必须是 00:00:00,000；
  5. 起点严格不早于上一条结束（不重叠），且每条 end > start（单调递增）；
  6. 字幕文本非空。

任一文件不合规 → 退出码 1，并打印 FAIL 原因。
"""

from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

TIMECODE_RE = re.compile(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})$")


def parse_timecode(match: re.Match[str], offset: int) -> int:
    hours, minutes, seconds, millis = (int(match.group(offset + i)) for i in range(4))
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def parse_srt(text: str) -> list[dict]:
    blocks = [block for block in re.split(r"\r?\n\r?\n", text.strip()) if block.strip()]
    cues: list[dict] = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            raise ValueError(f"区块过短: {block!r}")
        index_text = lines[0].strip()
        if not index_text.isdigit():
            raise ValueError(f"缺少序号: {lines[0]!r}")
        match = TIMECODE_RE.match(lines[1].strip())
        if not match:
            raise ValueError(f"时间码格式错误: {lines[1]!r}")
        body = "\n".join(lines[2:]).strip()
        if not body:
            raise ValueError(f"第 {index_text} 条字幕文本为空")
        cues.append(
            {
                "index": int(index_text),
                "start": parse_timecode(match, 1),
                "end": parse_timecode(match, 5),
                "text": body,
            }
        )
    return cues


def check_srt(name: str, raw: bytes) -> tuple[bool, list[str], list[dict]]:
    errors: list[str] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("文件带 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return False, [f"不是 UTF-8: {exc}"], []
    try:
        cues = parse_srt(text)
    except ValueError as exc:
        return False, [str(exc)], []
    if not cues:
        return False, ["没有任何字幕条"], []
    if cues[0]["start"] != 0:
        errors.append(f"首条起点是 {cues[0]['start']}ms，不是 0（应为 00:00:00,000）")
    for expected, cue in enumerate(cues, start=1):
        if cue["index"] != expected:
            errors.append(f"第 {expected} 条序号是 {cue['index']}，不连续")
        if cue["end"] <= cue["start"]:
            errors.append(f"第 {cue['index']} 条 end({cue['end']}) <= start({cue['start']})")
        if expected > 1 and cue["start"] < cues[expected - 2]["end"]:
            errors.append(
                f"第 {cue['index']} 条起点 {cue['start']}ms 早于上一条结束 "
                f"{cues[expected - 2]['end']}ms（重叠）"
            )
    return not errors, errors, cues


def iter_srt_files(paths: list[Path]):
    for path in paths:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                names = [name for name in archive.namelist() if name.lower().endswith(".srt")]
                if not names:
                    yield path, "<无 .srt 条目>", b"", "zip 里没有 .srt"
                    continue
                for name in sorted(names):
                    yield path, name, archive.read(name), None
        else:
            yield path, path.name, path.read_bytes(), None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SRT 时间码与结构校验")
    parser.add_argument("paths", nargs="+", help=".srt 文件或包含 .srt 的 .zip 包")
    args = parser.parse_args(argv)

    targets = [Path(p) for p in args.paths]
    expanded: list[Path] = []
    for target in targets:
        if target.is_dir():
            expanded.extend(sorted(target.glob("*.srt")))
        else:
            expanded.append(target)
    missing = [str(p) for p in expanded if not p.exists()]
    if missing:
        print(f"FAIL 文件不存在: {', '.join(missing)}")
        return 1
    targets = expanded

    total_files = 0
    total_cues = 0
    failed = 0
    for source, name, raw, note in iter_srt_files(targets):
        total_files += 1
        if note:
            failed += 1
            print(f"FAIL {source.name}:{name} — {note}")
            continue
        ok, errors, cues = check_srt(name, raw)
        if ok:
            total_cues += len(cues)
            print(
                f"PASS {source.name}:{name} 条数={len(cues)} "
                f"首条=00:00:00,000 末条={cues[-1]['end']}ms"
            )
        else:
            failed += 1
            print(f"FAIL {source.name}:{name}")
            for error in errors[:6]:
                print(f"       - {error}")

    print(f"\n合计 {total_files} 个 SRT 文件、{total_cues} 条字幕；失败 {failed} 个")
    if failed:
        print("❌ SRT 校验未通过")
        return 1
    print("✅ SRT 校验通过：全部从 00:00:00,000 开始且严格单调递增")
    return 0


if __name__ == "__main__":
    sys.exit(main())
