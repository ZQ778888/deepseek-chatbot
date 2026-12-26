from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

import pytest

from app.config import Settings
from app.services import model_client as model_client_module
from app.services.model_client import (
    DeepSeekChatClient,
    ModelToolCall,
    ModelNotConfiguredError,
    ModelTurn,
    UpstreamModelError,
)

FAKE_KEY = "sk-offline-client-test-not-a-real-key"


def make_settings(
    tmp_path: Path, *, api_key: Optional[str] = FAKE_KEY
) -> Settings:
    values: dict[str, Any] = {
        "chatbot_base_url": "https://api.example.test",
        "chatbot_model": "test-model",
        "chatbot_db_path": tmp_path / "client.sqlite3",
    }
    if api_key is not None:
        values["CHATBOT_API_KEY"] = api_key
    return Settings(_env_file=None, **values)


class FakeStream:
    def __init__(self, chunks: list[Any]) -> None:
        self._chunks = iter(chunks)
        self.closed = False

    def __aiter__(self) -> "FakeStream":
        return self

    async def __anext__(self) -> Any:
        try:
            return next(self._chunks)
        except StopIteration:
            raise StopAsyncIteration from None

    async def close(self) -> None:
        self.closed = True


class FakeSDK:
    instances: list["FakeSDK"] = []
    response_content: Optional[str] = "SDK 回复"
    response_tool_calls: list[Any] = []
    error: Optional[Exception] = None
    stream_chunks: list[Any] = []

    def __init__(self, **kwargs: Any) -> None:
        self.init_kwargs = kwargs
        self.closed = False
        self.calls: list[dict[str, Any]] = []
        self.last_stream: Optional[FakeStream] = None
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create)
        )
        FakeSDK.instances.append(self)

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if FakeSDK.error is not None:
            raise FakeSDK.error
        if kwargs.get("stream"):
            self.last_stream = FakeStream(FakeSDK.stream_chunks)
            return self.last_stream
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=FakeSDK.response_content,
                        tool_calls=list(FakeSDK.response_tool_calls)
                        or None,
                    )
                )
            ]
        )

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> type[FakeSDK]:
    FakeSDK.instances = []
    FakeSDK.response_content = "SDK 回复"
    FakeSDK.response_tool_calls = []
    FakeSDK.error = None
    FakeSDK.stream_chunks = []
    monkeypatch.setattr(model_client_module, "AsyncOpenAI", FakeSDK)
    return FakeSDK


def test_complete_uses_openai_compatible_client_and_settings(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    client = DeepSeekChatClient(make_settings(tmp_path))
    messages = [{"role": "user", "content": "你好"}]

    reply = asyncio.run(client.complete(messages))

    assert reply == "SDK 回复"
    [instance] = sdk.instances
    assert instance.init_kwargs == {
        "api_key": FAKE_KEY,
        "base_url": "https://api.example.test",
        "timeout": 60.0,
        "max_retries": 1,
    }
    assert instance.calls == [
        {"model": "test-model", "messages": messages}
    ]
    asyncio.run(client.aclose())
    assert instance.closed is True


def test_complete_with_tools_returns_tool_calls_and_tool_choice(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    sdk.response_content = None
    sdk.response_tool_calls = [
        SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(
                name="search_web",
                arguments='{"query":"DeepSeek"}',
            ),
        )
    ]
    messages = [{"role": "user", "content": "查一下 DeepSeek"}]
    tools = [{"type": "function", "function": {"name": "search_web"}}]
    client = DeepSeekChatClient(make_settings(tmp_path))

    turn = asyncio.run(
        client.complete_with_tools(
            messages, tools, tool_choice="auto"
        )
    )

    assert turn == ModelTurn(
        content=None,
        tool_calls=[
            ModelToolCall(
                id="call_1",
                name="search_web",
                arguments='{"query":"DeepSeek"}',
            )
        ],
    )
    [instance] = sdk.instances
    assert instance.calls == [
        {
            "model": "test-model",
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
        }
    ]
    asyncio.run(client.aclose())


def test_complete_preserves_tool_history_for_forced_final(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    sdk.response_content = "最终回答"
    tool_calls = [
        {
            "id": "call_1",
            "type": "function",
            "function": {
                "name": "search_web",
                "arguments": '{"query":"DeepSeek"}',
            },
        }
    ]
    messages = [
        {"role": "user", "content": "查一下 DeepSeek"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": tool_calls,
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "content": '{"results": []}',
        },
    ]
    client = DeepSeekChatClient(make_settings(tmp_path))

    reply = asyncio.run(client.complete(messages))

    assert reply == "最终回答"
    [instance] = sdk.instances
    assert instance.calls == [
        {"model": "test-model", "messages": messages}
    ]
    asyncio.run(client.aclose())


def test_stream_yields_only_nonempty_text_deltas(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    sdk.stream_chunks = [
        SimpleNamespace(choices=[]),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="你"))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=None))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="好"))]
        ),
    ]
    client = DeepSeekChatClient(make_settings(tmp_path))

    async def collect() -> list[str]:
        return [
            chunk
            async for chunk in client.stream(
                [{"role": "user", "content": "问"}]
            )
        ]

    chunks = asyncio.run(collect())

    assert chunks == ["你", "好"]
    [instance] = sdk.instances
    assert instance.calls[0]["stream"] is True
    assert instance.last_stream is not None
    assert instance.last_stream.closed is True
    asyncio.run(client.aclose())


def test_upstream_exception_is_wrapped_without_key(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    sdk.error = RuntimeError(f"provider exploded with {FAKE_KEY}")
    client = DeepSeekChatClient(make_settings(tmp_path))

    with pytest.raises(UpstreamModelError) as caught:
        asyncio.run(
            client.complete([{"role": "user", "content": "你好"}])
        )

    assert str(caught.value) == "模型服务暂时不可用"
    assert FAKE_KEY not in str(caught.value)
    assert caught.value.__cause__ is None


def test_missing_key_fails_before_sdk_is_constructed(
    tmp_path: Path, sdk: type[FakeSDK]
) -> None:
    client = DeepSeekChatClient(make_settings(tmp_path, api_key=None))

    with pytest.raises(ModelNotConfiguredError):
        asyncio.run(
            client.complete([{"role": "user", "content": "你好"}])
        )

    assert sdk.instances == []
