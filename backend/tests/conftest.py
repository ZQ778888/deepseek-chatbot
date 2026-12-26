from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.db import Database
from app.store.repository import ChatRepository


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """每个用例都从没有真实 Key 的环境开始，存储测试不访问网络。"""
    monkeypatch.delenv("CHATBOT_API_KEY", raising=False)


class FakeClock:
    """每次取时间就前进一秒，避免测试依赖真实时钟或 sleep。"""

    def __init__(self) -> None:
        self.current = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        now = self.current
        self.current += timedelta(seconds=1)
        return now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    db = Database.from_path(tmp_path / "chat.sqlite3")
    db.create_schema()
    try:
        yield db
    finally:
        db.dispose()


@pytest.fixture
def db_session(database: Database) -> Iterator[Session]:
    with database.session_factory() as session:
        yield session


@pytest.fixture
def repo(db_session: Session) -> ChatRepository:
    return ChatRepository(db_session)
