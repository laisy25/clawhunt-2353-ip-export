"""导出文件名与响应头。

命名规则（客户约定）：ip-{项目短 ID}-{yyyyMMdd}.{ext}
  * 项目短 ID 是 8 位小写十六进制，来自 ip_projects.short_id；
  * 日期取导出时刻在 IP_EXPORT_TZ（默认 Asia/Shanghai）下的日历日；
  * ext 只允许单个后缀：md→md、docx→docx、srt→zip（srt 是每条切片一个文件再打包，
    产物本身就是 zip，所以 ext 取实际扩展名 zip，不拼成 .srt.zip）。
"""

from __future__ import annotations

from datetime import datetime

FORMAT_EXT: dict[str, str] = {"md": "md", "docx": "docx", "srt": "zip"}

MEDIA_TYPES: dict[str, str] = {
    "md": "text/markdown; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "srt": "application/zip",
}


def build_filename(short_id: str, export_format: str, exported_at: datetime) -> str:
    if export_format not in FORMAT_EXT:
        raise ValueError(f"不支持的导出格式: {export_format}")
    return f"ip-{short_id}-{exported_at:%Y%m%d}.{FORMAT_EXT[export_format]}"


def build_content_disposition(file_name: str) -> str:
    """文件名只含 ASCII（短 ID 是十六进制、日期是数字），无需 RFC 5987 编码。"""
    return f'attachment; filename="{file_name}"'
