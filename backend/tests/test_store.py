from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, Settings
from app.db import Database
from app.models import Message
from app.store import (
    ChatRepository,
    InvalidMessageError,
    InvalidSessionIdError,
    SessionAlreadyExistsError,
    SessionNotFoundError,
)

FAKE_KEY = "sk-offline-test-not-a-real-key"


def test_api_key_is_secret_and_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHATBOT_API_KEY", FAKE_KEY)
    settings = Settings(_env_file=None)

    assert isinstance(settings.chatbot_api_key, SecretStr)
    assert settings.chatbot_api_key.get_secret_value() == FAKE_KEY
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in str(settings.model_dump())
    assert FAKE_KEY not in settings.model_dump_json()


def test_api_key_is_optional_and_only_reads_designated_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CHATBOT_API_KEY", raising=False)
    monkeypatch.setenv("API_KEY", FAKE_KEY)
    monkeypatch.setenv("CHATBOT_SECRET_KEY", FAKE_KEY)

    settings = Settings(_env_file=None)

    assert settings.chatbot_api_key is None


def test_relative_db_path_is_resolved_under_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHATBOT_DB_PATH", "data/test-from-env.db")
    settings = Settings(_env_file=None)

    assert settings.chatbot_db_path == BACKEND_DIR / "data/test-from-env.db"
    assert settings.chatbot_db_path.is_absolute()


def test_sqlite_foreign_keys_are_enabled(db_session: Session) -> None:
    enabled = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert enabled == 1


def test_create_list_and_get_sessions(
    database: Database, clock: Callable[[], datetime]
) -> None:
    with database.session_factory() as db:
        session_repo = ChatRepository(db, clock=clock)
        first = session_repo.create_session("first")
        generated = session_repo.create_session()

        assert first.id == "first"
        assert len(generated.id) == 32
        assert generated.id != first.id
        assert first.created_at.tzinfo == timezone.utc
        assert [item.id for item in session_repo.list_sessions()] == [
            generated.id,
            "first",
        ]
        assert session_repo.get_session("first").id == "first"
        assert session_repo.get_session("missing") is None

        with pytest.raises(SessionAlreadyExistsError):
            session_repo.create_session("first")
        assert session_repo.get_session("first") is not None


def test_most_recently_active_session_comes_first(
    database: Database, clock: Callable[[], datetime]
) -> None:
    with database.session_factory() as db:
        session_repo = ChatRepository(db, clock=clock)
        first = session_repo.create_session("first")
        second = session_repo.create_session("second")
        assert [item.id for item in session_repo.list_sessions()] == [
            second.id,
            first.id,
        ]

        session_repo.add_message("first", "user", "让我重新活跃")

        assert [item.id for item in session_repo.list_sessions()] == [
            first.id,
            second.id,
        ]
        assert first.updated_at > first.created_at
        assert first.updated_at > second.updated_at


def test_exchange_metadata_survives_reopen(
    database: Database, clock: Callable[[], datetime]
) -> None:
    db_path = Path(database.engine.url.database)
    steps = [{"type": "search", "query": "DeepSeek", "count": 2}]
    sources = [
        {
            "title": "示例来源",
            "url": "https://example.test/deepseek",
            "summary": "离线测试数据",
        }
    ]
    with database.session_factory() as db:
        session_repo = ChatRepository(db, clock=clock)
        session_repo.create_session("s1")
        session_repo.add_exchange("s1", "第一问", "第一答")
        session_repo.add_exchange(
            "s1", "第二问", "第二答", steps=steps, sources=sources
        )
        first_updated_at = session_repo.get_session("s1").updated_at

    database.dispose()
    reopened = Database.from_path(db_path)
    reopened.create_schema()
    try:
        with reopened.session_factory() as db:
            session_repo = ChatRepository(db)
            [session] = session_repo.list_sessions()
            messages = session_repo.list_messages("s1")

            assert session.id == "s1"
            assert session.created_at.tzinfo == timezone.utc
            assert session.updated_at == first_updated_at
            assert [item.role for item in messages] == [
                "user",
                "assistant",
                "user",
                "assistant",
            ]
            assert [item.content for item in messages] == [
                "第一问",
                "第一答",
                "第二问",
                "第二答",
            ]
            assert [item.id for item in messages] == sorted(
                item.id for item in messages
            )
            assert messages[2].steps == []
            assert messages[2].sources == []
            assert messages[3].steps == steps
            assert messages[3].sources == sources
            assert messages[3].created_at == first_updated_at
    finally:
        reopened.dispose()


def test_keyword_query_is_scoped_ordered_and_literal(
    database: Database, clock: Callable[[], datetime]
) -> None:
    with database.session_factory() as db:
        session_repo = ChatRepository(db, clock=clock)
        session_repo.create_session("target")
        session_repo.create_session("other")
        entries = [
            ("user", "DeepSeek 最新模型"),
            ("assistant", "DeepSeek 发布新版本"),
            ("user", "今天天气"),
            ("assistant", "晴天"),
            ("user", "进度 100%"),
            ("assistant", "字段 a_b"),
            ("user", "abc"),
        ]
        for role, content in entries:
            session_repo.add_message("target", role, content)
        session_repo.add_message("other", "user", "DeepSeek 属于另一个会话")

        all_messages = session_repo.list_messages("target")
        assert [item.content for item in all_messages] == [
            content for _, content in entries
        ]
        assert [item.id for item in all_messages] == sorted(
            item.id for item in all_messages
        )

        matches = session_repo.list_messages("target", keyword="deepseek")
        assert [item.content for item in matches] == [
            "DeepSeek 最新模型",
            "DeepSeek 发布新版本",
        ]
        assert all(item.session_id == "target" for item in matches)
        percent_hits = session_repo.list_messages("target", "%")
        assert [item.content for item in percent_hits] == ["进度 100%"]
        underscore_hits = session_repo.list_messages("target", "_")
        assert [item.content for item in underscore_hits] == ["字段 a_b"]
        assert session_repo.list_messages("target", keyword="   ") == all_messages
        assert session_repo.list_messages("target", keyword="没有命中") == []


def test_unknown_session_cannot_be_queried_or_written(
    repo: ChatRepository,
) -> None:
    with pytest.raises(SessionNotFoundError):
        repo.list_messages("missing")
    with pytest.raises(SessionNotFoundError):
        repo.list_messages("missing", keyword="x")
    with pytest.raises(SessionNotFoundError):
        repo.add_message("missing", "user", "你好")
    with pytest.raises(SessionNotFoundError):
        repo.add_exchange("missing", "你好", "你好")


def test_delete_session_cascades_messages(
    database: Database, clock: Callable[[], datetime]
) -> None:
    with database.session_factory() as db:
        session_repo = ChatRepository(db, clock=clock)
        session_repo.create_session("keep")
        session_repo.create_session("drop")
        session_repo.add_exchange("drop", "要删除的问题", "要删除的回答")
        session_repo.add_exchange("keep", "保留的问题", "保留的回答")

        assert session_repo.delete_session("drop") is True
        assert session_repo.get_session("drop") is None
        assert session_repo.delete_session("drop") is False
        with pytest.raises(SessionNotFoundError):
            session_repo.list_messages("drop")

        remaining = db.scalars(select(Message).order_by(Message.id)).all()
        assert [item.content for item in remaining] == ["保留的问题", "保留的回答"]
        assert all(item.session_id == "keep" for item in remaining)


@pytest.mark.parametrize(
    ("role", "content"),
    [("system", "不允许的角色"), ("user", ""), ("assistant", "   "), ("user", None)],
)
def test_invalid_message_is_rejected_without_writing(
    repo: ChatRepository, role: object, content: object
) -> None:
    repo.create_session("s1")
    with pytest.raises(InvalidMessageError):
        repo.add_message("s1", role, content)
    assert repo.list_messages("s1") == []


def test_blank_session_id_is_rejected(repo: ChatRepository) -> None:
    with pytest.raises(InvalidSessionIdError):
        repo.create_session("   ")
    with pytest.raises(InvalidSessionIdError):
        repo.create_session("")


def test_failed_exchange_rolls_back_both_rows_and_activity_time(
    repo: ChatRepository,
) -> None:
    session = repo.create_session("s1")
    before = session.updated_at

    with pytest.raises(StatementError):
        repo.add_exchange(
            "s1",
            "用户消息正常",
            "助手消息在写入 JSON 时失败",
            sources=[{"title": "坏数据", "payload": object()}],
        )

    assert repo.list_messages("s1") == []
    assert repo.get_session("s1").updated_at == before


def test_database_constraints_reject_bad_role_and_blank_content(
    repo: ChatRepository, db_session: Session
) -> None:
    repo.create_session("s1")
    db_session.add(Message(session_id="s1", role="system", content="不允许"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(Message(session_id="s1", role="user", content="   "))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    assert repo.list_messages("s1") == []
