"""用真实接口生成 3 种格式的虚构样例文件（samples/）。

    python tools/make_samples.py

流程与生产一致：建库 → 灌入虚构项目 → TestClient 调 GET /api/ip/projects/{id}/export
→ 把响应体原样落盘（文件名取响应头 X-Export-Filename），并把 srt zip 里的每个
.srt 解到 samples/srt/ 方便审阅。
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import init_models, make_engine, make_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from sample_fixture import (  # noqa: E402
    DEMO_OPERATOR_ID,
    DEMO_ORG_ID,
    DEMO_PROJECT_ID,
    DEMO_SITE_ID,
    seed_demo_project,
)

SAMPLES_DIR = REPO_ROOT / "samples"
HEADERS = {
    "X-Org-Id": str(DEMO_ORG_ID),
    "X-Site-Id": str(DEMO_SITE_ID),
    "X-Operator-Id": str(DEMO_OPERATOR_ID),
    "X-Request-Id": "make-samples",
}


def build_client() -> TestClient:
    settings = Settings(
        db_url="sqlite+pysqlite:///:memory:",
        timezone="Asia/Shanghai",
        docx_template=str(REPO_ROOT / "templates" / "ip_export_template.docx"),
        auto_create=False,
    )
    engine = make_engine(settings.db_url)
    init_models(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        seed_demo_project(session)
    return TestClient(create_app(settings=settings, engine=engine))


def main() -> int:
    SAMPLES_DIR.mkdir(exist_ok=True)
    for stale in SAMPLES_DIR.glob("ip-*"):
        if stale.is_file():
            stale.unlink()  # 旧日期的样例不留在交付目录里
    srt_dir = SAMPLES_DIR / "srt"
    if srt_dir.exists():
        for stale in srt_dir.glob("*.srt"):
            stale.unlink()
    srt_dir.mkdir(exist_ok=True)

    client = build_client()
    manifest: dict = {
        "project_short_id": "7f3c9a21",
        "note": "全部为虚构样例数据，不含真实个人信息与企业信息",
        "files": [],
    }

    for export_format in ("md", "docx", "srt"):
        response = client.get(
            f"/api/ip/projects/{DEMO_PROJECT_ID}/export",
            params={"format": export_format},
            headers=HEADERS,
        )
        print(f"{export_format}: HTTP {response.status_code} "
              f"{len(response.content)} 字节 · {response.headers.get('X-Export-Filename')}")
        if response.status_code != 200:
            print(response.text)
            return 1
        file_name = response.headers["X-Export-Filename"]
        target = SAMPLES_DIR / file_name
        target.write_bytes(response.content)
        entry = {
            "format": export_format,
            "file": file_name,
            "bytes": len(response.content),
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "audit_id": response.headers.get("X-Export-Audit-Id"),
            "outputs": int(response.headers.get("X-Export-Outputs", "0")),
        }
        if export_format == "srt":
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                names = sorted(n for n in archive.namelist() if n.endswith(".srt"))
                for name in names:
                    (srt_dir / Path(name).name).write_bytes(archive.read(name))
                entry["srt_files"] = names
                archive_manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                entry["clips"] = len(archive_manifest["clips"])
            print(f"  srt 切片文件: {', '.join(names)}")
        manifest["files"].append(entry)

    (SAMPLES_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"\n样例已写入 {SAMPLES_DIR}（manifest.json 记录 sha256 与导出编号）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
