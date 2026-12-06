"""真实 PostgreSQL 16 冒烟：同一套代码在 PG 上建表、导出、门禁、审计全跑一遍。

    $env:IP_EXPORT_DB_URL = "postgresql+psycopg://postgres@127.0.0.1:55432/ip_export_test"
    python tools/pg_smoke.py

与 pytest 的区别：pytest 跑内存 SQLite，本脚本验证 PostgreSQL 方言下的
UUID / JSONB / 时区列与事务行为，输出可直接作为证据。
"""

from __future__ import annotations

import io
import json
import os
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (REPO_ROOT, REPO_ROOT / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import init_models, make_engine, make_session_factory  # noqa: E402
from app.core.models import IpExportAudit, IpOutput  # noqa: E402
from app.main import create_app  # noqa: E402
from sample_fixture import (  # noqa: E402
    DEMO_OPERATOR_ID,
    DEMO_ORG_ID,
    DEMO_PROJECT_ID,
    DEMO_SITE_ID,
    seed_demo_project,
)
from validate_srt import check_srt  # noqa: E402

HEADERS = {
    "X-Org-Id": str(DEMO_ORG_ID),
    "X-Site-Id": str(DEMO_SITE_ID),
    "X-Operator-Id": str(DEMO_OPERATOR_ID),
}

FAILS = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global FAILS
    if not ok:
        FAILS += 1
    print(f"{'PASS' if ok else 'FAIL'} {label}{' — ' + detail if detail else ''}")


def main() -> int:
    url = os.environ.get("IP_EXPORT_DB_URL")
    if not url or not url.startswith("postgresql"):
        print("FAIL 需要 IP_EXPORT_DB_URL 指向 PostgreSQL（postgresql+psycopg://...）")
        return 1

    settings = Settings(
        db_url=url,
        timezone="Asia/Shanghai",
        docx_template=str(REPO_ROOT / "templates" / "ip_export_template.docx"),
    )
    engine = make_engine(url)
    with engine.connect() as connection:
        version = connection.execute(text("show server_version")).scalar_one()
    check("连接 PostgreSQL", True, f"server_version={version}")

    with engine.begin() as connection:
        connection.execute(text("drop schema public cascade"))
        connection.execute(text("create schema public"))

    init_models(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        seed_demo_project(session)

    with engine.connect() as connection:
        content_type = connection.execute(
            text(
                "select data_type from information_schema.columns "
                "where table_name = 'ip_outputs' and column_name = 'content'"
            )
        ).scalar_one()
        id_type = connection.execute(
            text(
                "select data_type from information_schema.columns "
                "where table_name = 'ip_outputs' and column_name = 'id'"
            )
        ).scalar_one()
        audit_created = connection.execute(
            text(
                "select data_type from information_schema.columns "
                "where table_name = 'ip_export_audits' and column_name = 'created_at'"
            )
        ).scalar_one()
        tables = {
            row[0]
            for row in connection.execute(
                text("select tablename from pg_tables where schemaname = 'public'")
            )
        }
    check("三张表建在 PostgreSQL", {"ip_projects", "ip_outputs", "ip_export_audits"} <= tables,
          "、".join(sorted(tables)))
    check("content 列落 JSONB", content_type == "jsonb", content_type)
    check("id 列用 UUID", id_type == "uuid", id_type)
    check("审计时间列带时区", audit_created.startswith("timestamp with time zone"), audit_created)

    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        payloads = {}
        for export_format in ("md", "docx", "srt"):
            response = client.get(
                f"/api/ip/projects/{DEMO_PROJECT_ID}/export",
                params={"format": export_format},
                headers=HEADERS,
            )
            check(f"{export_format} 导出 200", response.status_code == 200,
                  f"{len(response.content)} 字节 {response.headers.get('X-Export-Filename')}")
            payloads[export_format] = response.content

        with zipfile.ZipFile(io.BytesIO(payloads["srt"])) as archive:
            srt_names = sorted(name for name in archive.namelist() if name.endswith(".srt"))
            first_ok = all(
                check_srt(name, archive.read(name))[0] for name in srt_names
            )
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        check("SRT 三条切片各自成文件且首条 00:00:00,000",
              len(srt_names) == 3 and len(manifest["clips"]) == 3 and first_ok,
              ", ".join(srt_names))

        # JSONB 里的中文字段能原样读回（编码/排序规则验证）
        with factory() as session:
            clip = session.query(IpOutput).filter(IpOutput.kind == "clip").order_by(
                IpOutput.position
            ).first()
            check("JSONB 中文内容往返一致", clip.content["title"] == "为什么先做越南",
                  clip.content["title"])

            row = session.query(IpOutput).filter(IpOutput.kind == "summary").one()
            row.review_status = "draft"
            session.commit()

        blocked = client.get(
            f"/api/ip/projects/{DEMO_PROJECT_ID}/export",
            params={"format": "docx"},
            headers=HEADERS,
        )
        check("未审批产出返回 409", blocked.status_code == 409,
              blocked.json()["detail"].get("code", ""))

        with factory() as session:
            row = session.query(IpOutput).filter(IpOutput.kind == "summary").one()
            row.review_status = "approved"
            row.content = {"text": "电话 [PHONE_1]"}
            session.commit()

        placeholder = client.get(
            f"/api/ip/projects/{DEMO_PROJECT_ID}/export",
            params={"format": "md"},
            headers=HEADERS,
        )
        check("残留占位符返回 422", placeholder.status_code == 422,
              placeholder.json()["detail"].get("code", ""))

    with factory() as session:
        audits = session.query(IpExportAudit).order_by(IpExportAudit.created_at).all()
        outcomes = [row.outcome for row in audits]
        check("审计逐次落库", len(audits) == 5 and outcomes == [
            "success", "success", "success", "blocked_unapproved", "blocked_placeholder",
        ], ",".join(outcomes))
        check("审计记录操作人", all(row.operator_id == DEMO_OPERATOR_ID for row in audits))
        byte_size = audits[0].byte_size
        check("审计记录文件大小", byte_size > 0, str(byte_size))
    engine.dispose()

    print(f"\n{'✅ PostgreSQL 冒烟全部通过' if FAILS == 0 else f'❌ {FAILS} 项失败'}")
    return 0 if FAILS == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
