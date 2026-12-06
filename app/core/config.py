"""运行配置：只从环境变量读取，不在仓库里存任何密钥或客户参数。

环境变量
    IP_EXPORT_DB_URL        数据库连接串，默认 sqlite:///./ip_export_dev.db
    IP_EXPORT_TZ            导出日期/时间所用的时区，默认 Asia/Shanghai
    IP_EXPORT_DOCX_TEMPLATE docx 样式模板路径
    IP_EXPORT_MAX_BYTES     单次导出产物上限（字节），超过返回 413
    IP_EXPORT_AUTO_CREATE   1=启动时 create_all（仅本地开发），生产走 Alembic
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEMPLATE = REPO_ROOT / "templates" / "ip_export_template.docx"

DEFAULT_TIMEZONE = "Asia/Shanghai"


@dataclass(frozen=True)
class Settings:
    db_url: str = "sqlite:///./ip_export_dev.db"
    timezone: str = DEFAULT_TIMEZONE
    docx_template: str = str(DEFAULT_TEMPLATE)
    max_export_bytes: int = 8 * 1024 * 1024
    auto_create: bool = False

    @property
    def tzinfo(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def now(self) -> datetime:
        return datetime.now(self.tzinfo)


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        db_url=_env("IP_EXPORT_DB_URL", "sqlite:///./ip_export_dev.db"),
        timezone=_env("IP_EXPORT_TZ", DEFAULT_TIMEZONE),
        docx_template=_env("IP_EXPORT_DOCX_TEMPLATE", str(DEFAULT_TEMPLATE)),
        max_export_bytes=int(_env("IP_EXPORT_MAX_BYTES", str(8 * 1024 * 1024))),
        auto_create=_env("IP_EXPORT_AUTO_CREATE", "0") == "1",
    )
