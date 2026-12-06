"""生成 docx 样式模板模板文件：templates/ip_export_template.docx。

    python tools/make_docx_template.py

模板只承载样式定义（IPTitle/IPMeta/IPHeading/IPBody/IPBullet/IPQuote/IPCaption/
IPTableHeader/IPTableBody），导出时正文会被清空再按样式写内容。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.ip.export.docx_styles import STYLE_SPEC, build_template  # noqa: E402


def main() -> int:
    target = REPO_ROOT / "templates" / "ip_export_template.docx"
    build_template(target)
    print(f"已生成样式模板: {target.relative_to(REPO_ROOT)}（{target.stat().st_size} 字节）")
    print(f"样式数量: {len(STYLE_SPEC)}（{', '.join(STYLE_SPEC)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
