"""pytest 夹具：内存 SQLite + 真实 FastAPI 应用 + 虚构项目工厂。

每个用例一套独立的库，避免用例之间互相看见对方的审计行。
"""

from __future__ import annotations

import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (REPO_ROOT, REPO_ROOT / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.core.config import Settings  # noqa: E402
from app.core.db import init_models, make_engine, make_session_factory  # noqa: E402
from app.core.models import IpExportAudit, IpOutput, IpProject  # noqa: E402
from app.main import create_app  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
OTHER_ORG_ID = uuid.UUID("99999999-9999-4999-8999-999999999999")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
OPERATOR_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")
PROJECT_ID = uuid.UUID("44444444-4444-4444-8444-444444444444")
MISSING_PROJECT_ID = uuid.UUID("55555555-5555-4555-8555-555555555555")
SHORT_ID = "7f3c9a21"

HEADERS = {
    "X-Org-Id": str(ORG_ID),
    "X-Site-Id": str(SITE_ID),
    "X-Operator-Id": str(OPERATOR_ID),
    "X-Request-Id": "pytest",
}

SECTIONS: dict[str, dict] = {
    "title": {"text": "虚构节目：把本地化拆成三件事"},
    "summary": {"text": "这是一段虚构的节目简介，只用于测试，不含任何真实个人信息。"},
    "guest_intro": {
        "name": "虚构嘉宾",
        "title": "星屿品牌咨询 联合创始人",
        "bio": "虚构嘉宾简介：八年东南亚渠道与内容经验。",
    },
    "highlights": {"items": ["要点一：单国打法", "要点二：账期优先", "要点三：合规先于增长"]},
    "timeline": {
        "chapters": [
            {"start_ms": 0, "title": "开场", "summary": "为什么先做单国"},
            {"start_ms": 65_000, "title": "渠道", "summary": "账期与退换货"},
            {"start_ms": 750_000, "title": "内容", "summary": "一个选题三种剪法"},
        ]
    },
    "quotes": {
        "items": [
            {"text": "把一个国家当成一个省来做", "at_ms": 1_500},
            {"text": "本地化不是翻译"},
        ]
    },
}

CLIPS: list[dict] = [
    {
        "title": "clip one",
        "start_ms": 0,
        "end_ms": 10_000,
        "cues": [
            {"start_ms": 0, "end_ms": 2_000, "text": "第一句字幕"},
            {"start_ms": 2_000, "end_ms": 4_500, "text": "第二句字幕"},
        ],
    },
    {
        "title": "clip two",
        "start_ms": 600_000,
        "end_ms": 625_000,
        "cues": [
            {"start_ms": 600_000, "end_ms": 602_000, "text": "相对时间码从零开始"},
            {"start_ms": 603_500, "end_ms": 606_000, "text": "第二条字幕"},
        ],
    },
]


@dataclass
class SeedProject:
    factory: "SeedFactory"
    project_id: uuid.UUID
    short_id: str
    output_ids: dict[tuple[str, int], uuid.UUID] = field(default_factory=dict)

    def set_output(self, kind: str, *, position: int = 0, **fields) -> None:
        session = self.factory.session_factory()
        try:
            row = session.get(IpOutput, self.output_ids[(kind, position)])
            for key, value in fields.items():
                setattr(row, key, value)
            session.commit()
        finally:
            session.close()

    def add_output(self, kind: str, content: dict, *, position: int = 0,
                   review_status: str = "approved", guest_confirmed: bool = True) -> uuid.UUID:
        session = self.factory.session_factory()
        try:
            row = IpOutput(
                project_id=self.project_id,
                org_id=ORG_ID,
                site_id=SITE_ID,
                kind=kind,
                position=position,
                review_status=review_status,
                guest_confirmed=guest_confirmed,
                content=content,
                created_by=OPERATOR_ID,
            )
            session.add(row)
            session.commit()
            self.output_ids[(kind, position)] = row.id
            return row.id
        finally:
            session.close()

    def soft_delete_output(self, kind: str, *, position: int = 0) -> None:
        self.set_output(kind, position=position, deleted_at=datetime.now(timezone.utc))

    def soft_delete_project(self) -> None:
        session = self.factory.session_factory()
        try:
            project = session.get(IpProject, self.project_id)
            project.deleted_at = datetime.now(timezone.utc)
            session.commit()
        finally:
            session.close()

    def audits(self) -> list[IpExportAudit]:
        session = self.factory.session_factory()
        try:
            rows = session.query(IpExportAudit).order_by(IpExportAudit.created_at).all()
            for row in rows:
                session.expunge(row)
            return rows
        finally:
            session.close()


class SeedFactory:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def create(
        self,
        *,
        short_id: str = SHORT_ID,
        org_id: uuid.UUID = ORG_ID,
        site_id: uuid.UUID | None = SITE_ID,
        sections: dict[str, dict] | None = None,
        clips: list[dict] | None = None,
    ) -> SeedProject:
        sections = SECTIONS if sections is None else sections
        clips = CLIPS if clips is None else clips
        project_id = uuid.uuid4()
        seed = SeedProject(factory=self, project_id=project_id, short_id=short_id)
        session = self.session_factory()
        try:
            project = IpProject(
                id=project_id,
                org_id=org_id,
                site_id=site_id,
                short_id=short_id,
                title="虚构项目工作名",
                guest_name="虚构嘉宾",
                status="active",
                created_by=OPERATOR_ID,
            )
            session.add(project)
            rows = []
            for position, (kind, content) in enumerate(sections.items()):
                rows.append(
                    IpOutput(
                        project_id=project_id, org_id=org_id, site_id=site_id, kind=kind,
                        position=0, review_status="approved", guest_confirmed=True,
                        content=content, created_by=OPERATOR_ID,
                    )
                )
            for index, clip in enumerate(clips):
                rows.append(
                    IpOutput(
                        project_id=project_id, org_id=org_id, site_id=site_id, kind="clip",
                        position=index, review_status="approved", guest_confirmed=True,
                        content=clip, created_by=OPERATOR_ID,
                    )
                )
            session.add_all(rows)
            session.commit()
            for row in rows:
                seed.output_ids[(row.kind, row.position)] = row.id
        finally:
            session.close()
        return seed


@pytest.fixture()
def headers() -> dict[str, str]:
    return dict(HEADERS)


@pytest.fixture()
def engine():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_models(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture()
def settings():
    return Settings(
        db_url="sqlite+pysqlite:///:memory:",
        timezone="Asia/Shanghai",
        docx_template=str(REPO_ROOT / "templates" / "ip_export_template.docx"),
    )


@pytest.fixture()
def app(settings, engine):
    return create_app(settings=settings, engine=engine)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def seed_factory(session_factory) -> SeedFactory:
    return SeedFactory(session_factory)


@pytest.fixture()
def seed(seed_factory) -> SeedProject:
    return seed_factory.create()


@pytest.fixture()
def export_url():
    def build(project_id: uuid.UUID | str = PROJECT_ID) -> str:
        return f"/api/ip/projects/{project_id}/export"

    return build
