from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any, Optional

from app.db import Database
from app.models import ChatSession, Message
from app.schemas import ChatResponse
from app.services.model_client import (
    ChatModel,
    ModelNotConfiguredError,
    UpstreamModelError,
)
from app.store import (
    ChatRepository,
    SessionAlreadyExistsError,
    SessionNotFoundError,
)

logger = logging.getLogger(__name__)


class EmptyMessageError(Exception):
    """请求正文去除空白后为空。"""


class ChatService:
    """编排会话读写与模型调用；每次短事务独立获取 SQLAlchemy Session。"""

    def __init__(self, database: Database, model: ChatModel) -> None:
        self._database = database
        self._model = model

    @staticmethod
    def _clean_message(message: str) -> str:
        if not isinstance(message, str) or not message.strip():
            raise EmptyMessageError("消息不能为空")
        return message.strip()

    def _save_user_and_load_history(
        self, session_id: str, message: str
    ) -> list[dict[str, str]]:
        """先落库 user；会话不存在则自动创建，然后读取完整上下文。"""
        with self._database.session_factory() as db:
            repository = ChatRepository(db)
            if repository.get_session(session_id) is None:
                try:
                    repository.create_session(session_id)
                except SessionAlreadyExistsError:
                    pass
            repository.add_message(session_id, "user", message)
            records = repository.list_messages(session_id)
            return [
                {"role": record.role, "content": record.content}
                for record in records
            ]

    def start_user_turn(
        self, session_id: str, message: str
    ) -> list[dict[str, str]]:
        """校验并提交 user，再返回包含本轮提问的完整上下文。"""
        text = self._clean_message(message)
        return self._save_user_and_load_history(session_id, text)

    def save_assistant(
        self,
        session_id: str,
        reply: str,
        *,
        steps: Optional[list[dict[str, Any]]] = None,
        sources: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        with self._database.session_factory() as db:
            ChatRepository(db).add_message(
                session_id,
                "assistant",
                reply,
                steps=steps,
                sources=sources,
            )

    def list_sessions(self) -> list[ChatSession]:
        with self._database.session_factory() as db:
            return ChatRepository(db).list_sessions()

    def list_messages(
        self, session_id: str, keyword: Optional[str] = None
    ) -> list[Message]:
        with self._database.session_factory() as db:
            return ChatRepository(db).list_messages(session_id, keyword)

    def delete_session(self, session_id: str) -> None:
        with self._database.session_factory() as db:
            deleted = ChatRepository(db).delete_session(session_id)
        if not deleted:
            raise SessionNotFoundError(session_id)

    async def _complete(self, messages: list[dict[str, str]]) -> str:
        try:
            reply = await self._model.complete(messages)
        except ModelNotConfiguredError:
            raise
        except Exception:
            logger.warning("Model completion failed")
            raise UpstreamModelError("模型服务暂时不可用") from None
        if not isinstance(reply, str) or not reply.strip():
            logger.warning("Model completion returned an empty reply")
            raise UpstreamModelError("模型服务暂时不可用")
        return reply

    async def chat(self, session_id: str, message: str) -> ChatResponse:
        history = self.start_user_turn(session_id, message)
        reply = await self._complete(history)
        self.save_assistant(session_id, reply)
        return ChatResponse(session_id=session_id, reply=reply)

    @staticmethod
    async def _next_nonempty(
        upstream: AsyncIterator[str],
    ) -> Optional[str]:
        while True:
            try:
                chunk = await upstream.__anext__()
            except StopAsyncIteration:
                return None
            if not isinstance(chunk, str):
                raise UpstreamModelError("模型服务暂时不可用")
            if chunk:
                return chunk

    @staticmethod
    async def _close_stream(upstream: AsyncIterator[str]) -> None:
        close = getattr(upstream, "aclose", None)
        if close is not None:
            try:
                await close()
            except Exception:
                pass

    async def open_stream(
        self, session_id: str, message: str
    ) -> AsyncIterator[str]:
        """先取得首个分片再返回响应，使首片前的错误仍能映射为 502/503。"""
        text = self._clean_message(message)
        history = self._save_user_and_load_history(session_id, text)
        upstream: Optional[AsyncIterator[str]] = None
        try:
            upstream = self._model.stream(history)
            first = await self._next_nonempty(upstream)
            if first is None:
                raise UpstreamModelError("模型服务暂时不可用")
        except ModelNotConfiguredError:
            if upstream is not None:
                await self._close_stream(upstream)
            raise
        except Exception:
            if upstream is not None:
                await self._close_stream(upstream)
            logger.warning("Model stream failed before the first chunk")
            raise UpstreamModelError("模型服务暂时不可用") from None
        return self._relay_stream(session_id, upstream, first)

    async def _relay_stream(
        self,
        session_id: str,
        upstream: AsyncIterator[str],
        first: str,
    ) -> AsyncIterator[str]:
        parts = [first]
        try:
            yield first
            async for chunk in upstream:
                if not isinstance(chunk, str):
                    raise UpstreamModelError("模型服务暂时不可用")
                if not chunk:
                    continue
                parts.append(chunk)
                yield chunk
        except Exception:
            logger.warning("Model stream was interrupted before completion")
            return
        finally:
            await self._close_stream(upstream)
        try:
            self.save_assistant(session_id, "".join(parts))
        except Exception:
            logger.warning("Failed to persist streamed assistant reply")
