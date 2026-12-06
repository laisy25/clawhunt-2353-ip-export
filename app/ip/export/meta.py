"""三种入口共用的导出元信息（文件名、页脚、审计编号、时区）。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ExportMeta:
    project_short_id: str
    export_format: str
    exported_at: datetime
    timezone: str
    operator_id: str
    audit_id: uuid.UUID

    @property
    def moment_text(self) -> str:
        return self.exported_at.strftime("%Y-%m-%d %H:%M")

    @property
    def day_text(self) -> str:
        return self.exported_at.strftime("%Y-%m-%d")


def format_clock(ms: int) -> str:
    """毫秒 → HH:MM:SS（章节时间轴、金句时间点用）。"""
    total_seconds = max(0, ms) // 1000
    hours, rest = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
