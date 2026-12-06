"""导出的领域错误：带 HTTP 状态、机器可读 code、审计 outcome 与附加字段。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExportError(Exception):
    code: str
    http_status: int
    message: str
    outcome: str
    extra: dict = field(default_factory=dict)

    def __str__(self) -> str:  # pragma: no cover - 仅日志用
        return f"{self.code}: {self.message}"

    @property
    def detail(self) -> dict:
        body = {"code": self.code, "message": self.message}
        body.update(self.extra)
        return body
