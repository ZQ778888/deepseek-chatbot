from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Iterator, Sequence
from pathlib import Path
from typing import Any, Optional

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

FAKE_KEY = "sk-offline-api-test-not-a-real-key"
DEFAULT_REPLY = "这是助手回复"
DEFAULT_CHUNKS = ("这是", "助手", "回复")


class FakeModel:
    """离线假模型：记录收到的上下文，可配置普通/流式失败。"""

    def __init__(
        self,
        *,
        reply: str = DEFAULT_REPLY,
        chunks: Sequence[str] = DEFAULT_CHUNKS,
        complete_error: Optional[Exception] = None,
        stream_error: Optional[Exception] = None,
        fail_after_first: bool = False,
    ) -> None:
        self.reply = reply
        self.chunks = list(chunks)
        self.complete_error = complete_error
        self.stream_error = stream_error
        self.fail_after_first = fail_after_first
        self.complete_calls: list[list[dict[str, str]]] = []
        self.stream_calls: list[list[dict[str, str]]] = []
        self.closed = False

    async def complete(
        self, messages: Sequence[dict[str, str]]
    ) -> str:
        self.complete_calls.append(
            [dict(message) for message in messages]
        )
        if self.complete_error is not None:
            raise self.complete_error
        return self.reply

    async def stream(
        self, messages: Sequence[dict[str, str]]
    ) -> AsyncIterator[str]:
        self.stream_calls.append([dict(message) for message in messages])
        if self.stream_error is not None and not self.fail_after_first:
            raise self.stream_error
        for index, chunk in enumerate(self.chunks):
            if (
                self.fail_after_first
                and index == 1
                and self.stream_error is not None
            ):
                raise self.stream_error
            yield chunk
        if (
            self.fail_after_first
            and len(self.chunks) <= 1
            and self.stream_error is not None
        ):
            raise self.stream_error

    async def aclose(self) -> None:
        self.closed = True


def make_settings(
    tmp_path: Path, *, api_key: Optional[str] = None
) -> Settings:
    values: dict[str, Any] = {
        "chatbot_db_path": tmp_path / "api.sqlite3"
    }
    if api_key is not None:
        values["CHATBOT_API_KEY"] = api_key
    return Settings(_env_file=None, **values)


@pytest.fixture
def fake_model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def client(
    tmp_path: Path, fake_model: FakeModel
) -> Iterator[TestClient]:
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=fake_model,
    )
    with TestClient(app) as test_client:
        yield test_client


def test_startup_creates_database_and_empty_sessions_list(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "startup.sqlite3"
    assert not db_path.exists()
    settings = Settings(
        _env_file=None, chatbot_db_path=db_path
    )
    app = create_app(settings=settings, model_client=FakeModel())

    with TestClient(app) as client:
        assert db_path.exists()
        response = client.get("/sessions")
        assert response.status_code == 200
        assert response.json() == {"sessions": []}


def test_chat_auto_creates_session_and_persists_exchange(
    client: TestClient, fake_model: FakeModel
) -> None:
    response = client.post(
        "/chat", json={"session_id": "s1", "message": "你好"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "session_id": "s1",
        "reply": DEFAULT_REPLY,
    }
    assert fake_model.complete_calls == [
        [{"role": "user", "content": "你好"}]
    ]
    sessions = client.get("/sessions").json()["sessions"]
    assert [session["id"] for session in sessions] == ["s1"]
    assert set(sessions[0]) == {"id", "created_at", "updated_at"}

    history = client.get("/sessions/s1/messages").json()
    assert history["session_id"] == "s1"
    assert [
        (message["role"], message["content"])
        for message in history["messages"]
    ] == [("user", "你好"), ("assistant", DEFAULT_REPLY)]
    assert all(message["steps"] == [] for message in history["messages"])
    assert all(message["sources"] == [] for message in history["messages"])


def test_chat_sends_full_history_and_isolates_sessions(
    client: TestClient, fake_model: FakeModel
) -> None:
    client.post(
        "/chat", json={"session_id": "s1", "message": "第一问"}
    )
    client.post(
        "/chat", json={"session_id": "s1", "message": "第二问"}
    )
    client.post(
        "/chat", json={"session_id": "s2", "message": "旁支问题"}
    )

    assert fake_model.complete_calls[1] == [
        {"role": "user", "content": "第一问"},
        {"role": "assistant", "content": DEFAULT_REPLY},
        {"role": "user", "content": "第二问"},
    ]
    assert fake_model.complete_calls[2] == [
        {"role": "user", "content": "旁支问题"}
    ]
    assert len(client.get("/sessions/s1/messages").json()["messages"]) == 4
    assert len(client.get("/sessions/s2/messages").json()["messages"]) == 2


@pytest.mark.parametrize("message", ["", "   ", "\n\t"])
def test_empty_message_returns_400_without_side_effects(
    client: TestClient,
    fake_model: FakeModel,
    message: str,
) -> None:
    response = client.post(
        "/chat", json={"session_id": "s1", "message": message}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "消息不能为空"}
    assert fake_model.complete_calls == []
    assert client.get("/sessions").json() == {"sessions": []}


def test_blank_session_id_returns_400_without_side_effects(
    client: TestClient, fake_model: FakeModel
) -> None:
    response = client.post(
        "/chat", json={"session_id": "   ", "message": "你好"}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "会话 ID 不合法"}
    assert fake_model.complete_calls == []
    assert client.get("/sessions").json() == {"sessions": []}


def test_validation_errors_return_safe_422(
    client: TestClient,
) -> None:
    missing = client.post("/chat", json={"session_id": "s1"})
    wrong_type = client.post(
        "/chat",
        json={"session_id": "s1", "message": [FAKE_KEY]},
    )

    assert missing.status_code == 422
    assert missing.json() == {"detail": "请求参数校验失败"}
    assert wrong_type.status_code == 422
    assert wrong_type.json() == {"detail": "请求参数校验失败"}
    assert FAKE_KEY not in wrong_type.text


def test_upstream_failure_returns_safe_502_and_keeps_user_message(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    failing_model = FakeModel(
        complete_error=RuntimeError(f"provider failed, key={FAKE_KEY}")
    )
    app = create_app(
        settings=make_settings(tmp_path, api_key=FAKE_KEY),
        model_client=failing_model,
    )

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        response = client.post(
            "/chat", json={"session_id": "s1", "message": "会失败的问题"}
        )
        assert response.status_code == 502
        assert response.json() == {"detail": "模型服务暂时不可用"}
        assert FAKE_KEY not in response.text
        assert FAKE_KEY not in caplog.text

        history = client.get("/sessions/s1/messages").json()
        assert [
            (message["role"], message["content"])
            for message in history["messages"]
        ] == [("user", "会失败的问题")]


def test_missing_key_returns_503_without_network(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)
    assert settings.chatbot_api_key is None
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.post(
            "/chat", json={"session_id": "s1", "message": "没有配置 Key"}
        )
        assert response.status_code == 503
        assert response.json() == {"detail": "模型服务未配置"}

        history = client.get("/sessions/s1/messages").json()
        assert [message["role"] for message in history["messages"]] == [
            "user"
        ]


def test_stream_missing_key_returns_503_without_network(
    tmp_path: Path,
) -> None:
    app = create_app(settings=make_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post(
            "/chat/stream",
            json={"session_id": "s1", "message": "流式请求没有配置 Key"},
        )
        assert response.status_code == 503
        assert response.json() == {"detail": "模型服务未配置"}
        history = client.get("/sessions/s1/messages").json()
        assert [message["role"] for message in history["messages"]] == [
            "user"
        ]


def test_stream_returns_plain_text_and_persists_assistant(
    client: TestClient, fake_model: FakeModel
) -> None:
    with client.stream(
        "POST",
        "/chat/stream",
        json={"session_id": "s1", "message": "讲讲流式"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")
        body = "".join(response.iter_text())

    assert body == DEFAULT_REPLY
    assert fake_model.complete_calls == []
    assert fake_model.stream_calls == [
        [{"role": "user", "content": "讲讲流式"}]
    ]
    history = client.get("/sessions/s1/messages").json()
    assert [
        (message["role"], message["content"])
        for message in history["messages"]
    ] == [("user", "讲讲流式"), ("assistant", DEFAULT_REPLY)]


def test_stream_failure_before_first_chunk_returns_safe_502(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    failing_model = FakeModel(
        stream_error=RuntimeError(f"stream failed, key={FAKE_KEY}")
    )
    app = create_app(
        settings=make_settings(tmp_path, api_key=FAKE_KEY),
        model_client=failing_model,
    )

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        response = client.post(
            "/chat/stream",
            json={"session_id": "s1", "message": "流式上游失败"},
        )
        assert response.status_code == 502
        assert response.json() == {"detail": "模型服务暂时不可用"}
        assert FAKE_KEY not in response.text
        assert FAKE_KEY not in caplog.text
        history = client.get("/sessions/s1/messages").json()
        assert [message["role"] for message in history["messages"]] == [
            "user"
        ]


def test_stream_failure_after_first_chunk_does_not_persist_partial_reply(
    tmp_path: Path,
) -> None:
    failing_model = FakeModel(
        chunks=("第一段", "不会到达"),
        stream_error=RuntimeError("mid-stream disconnect"),
        fail_after_first=True,
    )
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=failing_model,
    )

    with TestClient(app) as client:
        with client.stream(
            "POST",
            "/chat/stream",
            json={"session_id": "s1", "message": "中途断流"},
        ) as response:
            assert response.status_code == 200
            body = "".join(response.iter_text())

        assert body == "第一段"
        history = client.get("/sessions/s1/messages").json()
        assert [
            (message["role"], message["content"])
            for message in history["messages"]
        ] == [("user", "中途断流")]


def test_keyword_query_returns_ordered_matches_from_current_session_only(
    client: TestClient,
) -> None:
    client.post(
        "/chat",
        json={"session_id": "s1", "message": "DeepSeek 最新模型"},
    )
    client.post(
        "/chat", json={"session_id": "s1", "message": "今天天气如何"}
    )
    client.post(
        "/chat", json={"session_id": "s1", "message": "进度 100%"}
    )
    client.post(
        "/chat",
        json={"session_id": "s2", "message": "DeepSeek 另一个会话"},
    )

    matches = client.get(
        "/sessions/s1/messages", params={"keyword": "deepseek"}
    )
    assert matches.status_code == 200
    assert [
        message["content"] for message in matches.json()["messages"]
    ] == ["DeepSeek 最新模型"]

    percent = client.get(
        "/sessions/s1/messages", params={"keyword": "%"}
    )
    assert [
        message["content"] for message in percent.json()["messages"]
    ] == ["进度 100%"]

    all_messages = client.get("/sessions/s1/messages").json()["messages"]
    ids = [message["id"] for message in all_messages]
    assert ids == sorted(ids)
    assert all(message["session_id"] == "s1" for message in all_messages)


def test_unknown_session_messages_and_delete_return_404(
    client: TestClient,
) -> None:
    messages = client.get("/sessions/missing/messages")
    deleted = client.delete("/sessions/missing")

    assert messages.status_code == 404
    assert messages.json() == {"detail": "会话不存在"}
    assert deleted.status_code == 404
    assert deleted.json() == {"detail": "会话不存在"}


def test_delete_session_returns_204_and_removes_only_that_session(
    client: TestClient,
) -> None:
    client.post(
        "/chat", json={"session_id": "drop", "message": "要删除"}
    )
    client.post(
        "/chat", json={"session_id": "keep", "message": "要保留"}
    )

    response = client.delete("/sessions/drop")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/sessions/drop/messages").status_code == 404
    assert client.delete("/sessions/drop").status_code == 404
    assert [
        session["id"]
        for session in client.get("/sessions").json()["sessions"]
    ] == ["keep"]
    assert len(client.get("/sessions/keep/messages").json()["messages"]) == 2


def test_agent_placeholder_returns_503_without_calling_model(
    client: TestClient, fake_model: FakeModel
) -> None:
    response = client.post(
        "/agent",
        json={"session_id": "s1", "message": "最新消息是什么"},
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Agent 功能尚未启用"}
    assert fake_model.complete_calls == []
    assert client.get("/sessions").json() == {"sessions": []}


def test_cors_allows_local_frontend_origin(client: TestClient) -> None:
    allowed = client.get(
        "/sessions",
        headers={"Origin": "http://localhost:5173"},
    )
    denied = client.get(
        "/sessions", headers={"Origin": "https://example.invalid"}
    )

    assert (
        allowed.headers.get("access-control-allow-origin")
        == "http://localhost:5173"
    )
    assert "access-control-allow-origin" not in denied.headers
