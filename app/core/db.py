"""SQLAlchemy 引擎/会话与 Base。

生产是 PostgreSQL 16（pgvector 镜像），本地/测试默认 SQLite；
两边的差异只留在这一层：JSON 列在 PostgreSQL 上落 JSONB，UUID 用 SQLAlchemy 的
可移植 Uuid 类型，不写方言专属 SQL。
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def make_engine(db_url: str) -> Engine:
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if db_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in db_url:
            # 内存库必须共用同一条连接，否则每个会话拿到的是空库
            kwargs["poolclass"] = StaticPool
    return create_engine(db_url, **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def init_models(engine: Engine) -> None:
    from app.core import models  # noqa: F401  确保表注册到 Base.metadata

    Base.metadata.create_all(engine)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
