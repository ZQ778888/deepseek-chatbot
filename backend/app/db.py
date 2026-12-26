from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """所有 ORM 模型的声明式基类。"""


def sqlite_url(path: Path | str) -> str:
    """把本地 SQLite 文件路径转成 SQLAlchemy URL。"""
    resolved = Path(path).expanduser().resolve()
    return URL.create("sqlite", database=str(resolved)).render_as_string(
        hide_password=False
    )


def _enable_sqlite_foreign_keys(
    dbapi_connection: Any, _connection_record: Any
) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_db_engine(database_url: str, *, echo: bool = False) -> Engine:
    """创建 Engine；SQLite 同样启用外键，内存库复用同一连接。"""
    url = make_url(database_url)
    options: dict[str, Any] = {"echo": echo}
    is_sqlite = url.get_backend_name() == "sqlite"
    if is_sqlite:
        options["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            options["poolclass"] = StaticPool
    engine = create_engine(url, **options)
    if is_sqlite:
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


class Database:
    """封装 Engine 与 Session 工厂，便于测试替换和资源释放。"""

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        self.engine = create_db_engine(database_url, echo=echo)
        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )

    @classmethod
    def from_path(cls, path: Path | str, *, echo: bool = False) -> "Database":
        resolved = Path(path).expanduser().resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        return cls(sqlite_url(resolved), echo=echo)

    def create_schema(self) -> None:
        # 延迟导入，确保模型已注册到 Base.metadata 后再建表。
        from app import models  # noqa: F401

        Base.metadata.create_all(self.engine)

    def dispose(self) -> None:
        self.engine.dispose()
