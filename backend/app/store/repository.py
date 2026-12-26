from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ChatSession, Message, utcnow

Role = Literal["user", "assistant"]
_VALID_ROLES = frozenset({"user", "assistant"})
Metadata = Sequence[Mapping[str, Any]]


class StoreError(Exception):
    """存储层业务错误的公共基类。"""


class SessionNotFoundError(StoreError, LookupError):
    def __init__(self, session_id: str) -> None:
        super().__init__(f"session not found: {session_id}")
        self.session_id = session_id


class SessionAlreadyExistsError(StoreError, ValueError):
    def __init__(self, session_id: str) -> None:
        super().__init__(f"session already exists: {session_id}")
        self.session_id = session_id


class InvalidSessionIdError(StoreError, ValueError):
    pass


class InvalidMessageError(StoreError, ValueError):
    pass


class ChatRepository:
    """会话与消息的唯一持久化入口；不负责调用模型或处理 HTTP。"""

    def __init__(
        self,
        db: Session,
        *,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._db = db
        self._clock = clock

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None:
            return now.replace(tzinfo=timezone.utc)
        return now.astimezone(timezone.utc)

    def _require_session(self, session_id: str) -> ChatSession:
        record = self._db.get(ChatSession, session_id)
        if record is None:
            raise SessionNotFoundError(session_id)
        return record

    def _commit(self) -> None:
        try:
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

    @staticmethod
    def _metadata(items: Metadata | None, field: str) -> list[dict[str, Any]]:
        if items is None:
            return []
        if any(not isinstance(item, Mapping) for item in items):
            raise InvalidMessageError(f"{field} must contain objects")
        return [dict(item) for item in items]

    def _make_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        steps: Metadata | None = None,
        sources: Metadata | None = None,
    ) -> Message:
        if role not in _VALID_ROLES:
            raise InvalidMessageError("role must be 'user' or 'assistant'")
        if not isinstance(content, str) or not content.strip():
            raise InvalidMessageError("content must not be blank")
        return Message(
            session_id=session_id,
            role=role,
            content=content,
            steps=self._metadata(steps, "steps"),
            sources=self._metadata(sources, "sources"),
        )

    def create_session(self, session_id: str | None = None) -> ChatSession:
        """创建会话；不传 ID 时生成 32 位十六进制 UUID。"""
        if session_id is None:
            session_id = uuid4().hex
        if not isinstance(session_id, str) or not session_id.strip():
            raise InvalidSessionIdError("session_id must not be blank")
        if self._db.get(ChatSession, session_id) is not None:
            raise SessionAlreadyExistsError(session_id)
        now = self._now()
        record = ChatSession(
            id=session_id,
            created_at=now,
            updated_at=now,
        )
        self._db.add(record)
        try:
            self._commit()
        except IntegrityError as exc:
            raise SessionAlreadyExistsError(session_id) from exc
        self._db.refresh(record)
        return record

    def get_session(self, session_id: str) -> ChatSession | None:
        return self._db.get(ChatSession, session_id)

    def list_sessions(self) -> list[ChatSession]:
        """最近活跃的会话排在最前；时间相同用 ID 保证顺序稳定。"""
        statement = select(ChatSession).order_by(
            ChatSession.updated_at.desc(),
            ChatSession.created_at.desc(),
            ChatSession.id.desc(),
        )
        return list(self._db.scalars(statement).all())

    def delete_session(self, session_id: str) -> bool:
        """删除会话及其消息；会话不存在返回 False，便于路由层给 404。"""
        record = self.get_session(session_id)
        if record is None:
            return False
        self._db.delete(record)
        self._commit()
        return True

    def add_message(
        self,
        session_id: str,
        role: Role | str,
        content: str,
        *,
        steps: Metadata | None = None,
        sources: Metadata | None = None,
    ) -> Message:
        """追加单条消息并推进会话活跃时间。"""
        session = self._require_session(session_id)
        record = self._make_message(
            session_id,
            role,
            content,
            steps=steps,
            sources=sources,
        )
        now = self._now()
        record.created_at = now
        session.updated_at = now
        self._db.add(record)
        self._commit()
        self._db.refresh(record)
        return record

    def add_exchange(
        self,
        session_id: str,
        user_content: str,
        assistant_content: str,
        *,
        steps: Metadata | None = None,
        sources: Metadata | None = None,
    ) -> tuple[Message, Message]:
        """同一事务写入一轮 user + assistant，任一条失败则整轮回滚。"""
        session = self._require_session(session_id)
        user = self._make_message(session_id, "user", user_content)
        assistant = self._make_message(
            session_id,
            "assistant",
            assistant_content,
            steps=steps,
            sources=sources,
        )
        now = self._now()
        user.created_at = now
        assistant.created_at = now
        session.updated_at = now
        try:
            self._db.add(user)
            self._db.flush()
            self._db.add(assistant)
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise
        self._db.refresh(user)
        self._db.refresh(assistant)
        return user, assistant

    def list_messages(
        self,
        session_id: str,
        keyword: str | None = None,
    ) -> list[Message]:
        """按 ID 正序返回当前会话消息；keyword 做字面、忽略大小写的包含匹配。"""
        self._require_session(session_id)
        statement = select(Message).where(Message.session_id == session_id)
        term = keyword.strip() if keyword else ""
        if term:
            statement = statement.where(
                Message.content.icontains(term, autoescape=True)
            )
        statement = statement.order_by(Message.id.asc())
        return list(self._db.scalars(statement).all())
