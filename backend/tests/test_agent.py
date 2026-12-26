from __future__ import annotations

import asyncio
import copy
import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Optional

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.loop import AgentLoop, MAX_TOOL_ROUNDS
from app.agent.search_tool import (
    DEFAULT_RESULT_COUNT,
    DeepSeekSearchTool,
    MAX_RESULT_COUNT,
    MAX_SUMMARY_CHARS,
    MAX_TITLE_CHARS,
    SearchToolError,
)
from app.config import Settings
from app.main import create_app
from app.services.model_client import ModelToolCall, ModelTurn

FAKE_KEY = "sk-offline-agent-test-not-a-real-key"


def make_settings(
    tmp_path: Path, *, api_key: Optional[str] = None
) -> Settings:
    values: dict[str, Any] = {
        "chatbot_db_path": tmp_path / "agent.sqlite3",
        "chatbot_search_url": "https://search.example.test/v1/tools/search",
    }
    if api_key is not None:
        values["CHATBOT_API_KEY"] = api_key
    return Settings(_env_file=None, **values)


def search_call(
    query: str, *, count: Optional[int] = None, call_id: str = "call_1"
) -> ModelToolCall:
    arguments: dict[str, Any] = {"query": query}
    if count is not None:
        arguments["count"] = count
    return ModelToolCall(
        id=call_id,
        name="search_web",
        arguments=json.dumps(arguments, ensure_ascii=False),
    )


class ScriptedAgentModel:
    """按脚本返回 ModelTurn 或抛出异常的离线 Agent 模型。"""

    def __init__(self, responses: Sequence[object]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        raise AssertionError("Agent 路径应使用 complete_with_tools")

    async def complete_with_tools(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        tool_choice: str = "auto",
    ) -> ModelTurn:
        self.calls.append(
            {
                "messages": copy.deepcopy(list(messages)),
                "tools": copy.deepcopy(list(tools)),
                "tool_choice": tool_choice,
            }
        )
        if not self._responses:
            raise AssertionError("unexpected extra model call")
        item = self._responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, ModelTurn)
        return item

    async def aclose(self) -> None:
        self.closed = True


class FakeSearchTool:
    def __init__(
        self,
        results: Optional[Mapping[str, list[dict[str, str]]]] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        self.results = dict(results or {})
        self.error = error
        self.calls: list[tuple[str, Optional[int]]] = []
        self.closed = False

    async def search_web(
        self, query: str, count: Optional[int] = None
    ) -> list[dict[str, str]]:
        self.calls.append((query, count))
        if self.error is not None:
            raise self.error
        return [dict(item) for item in self.results.get(query, [])]

    async def aclose(self) -> None:
        self.closed = True


def test_search_tool_posts_bounded_count_truncates_and_dedupes(
    tmp_path: Path,
) -> None:
    captured: dict[str, Any] = {}
    raw_results = [
        {
            "title": "A" * 300,
            "url": "https://Example.test/news/1/?q=deepseek#first",
            "summary": "S" * 900,
        },
        {
            "title": "重复 A",
            "url": "https://example.test/news/1?q=deepseek#again",
            "summary": "duplicate",
        },
        {
            "title": "B",
            "url": "https://example.test/b",
            "summary": "",
            "snippet": "fallback snippet",
        },
        *[
            {
                "title": f"结果 {index}",
                "url": f"https://example.test/{index}",
                "summary": f"summary {index}",
            }
            for index in range(3, 8)
        ],
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content)
        captured["timeout"] = request.extensions["timeout"]["read"]
        return httpx.Response(
            200, json={"type": "text", "results": raw_results}
        )

    async def scenario() -> list[dict[str, str]]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(30.0),
        ) as sdk_client:
            tool = DeepSeekSearchTool(
                make_settings(tmp_path, api_key=FAKE_KEY),
                client=sdk_client,
            )
            return await tool.search_web("  deepseek  ", 99)

    results = asyncio.run(scenario())

    assert captured == {
        "method": "POST",
        "url": "https://search.example.test/v1/tools/search",
        "authorization": f"Bearer {FAKE_KEY}",
        "body": {"type": "text", "query": "deepseek", "count": 5},
        "timeout": 30.0,
    }
    assert len(results) == MAX_RESULT_COUNT == 5
    assert [item["title"] for item in results[2:]] == [
        f"结果 {index}" for index in range(3, 6)
    ]
    first = results[0]
    assert len(first["title"]) == MAX_TITLE_CHARS
    assert first["title"].endswith("…")
    assert len(first["summary"]) == MAX_SUMMARY_CHARS
    assert first["summary"].endswith("…")
    assert set(first) == {"title", "url", "summary"}
    assert results[1]["summary"] == "fallback snippet"


def test_search_tool_default_count_is_three(tmp_path: Path) -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": f"结果 {index}",
                        "url": f"https://example.test/{index}",
                        "summary": "summary",
                    }
                    for index in range(10)
                ]
            },
        )

    async def scenario() -> list[dict[str, str]]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as sdk_client:
            tool = DeepSeekSearchTool(
                make_settings(tmp_path, api_key=FAKE_KEY),
                client=sdk_client,
            )
            return await tool.search_web("DeepSeek")

    results = asyncio.run(scenario())

    assert captured["count"] == DEFAULT_RESULT_COUNT == 3
    assert len(results) == DEFAULT_RESULT_COUNT


def test_search_tool_http_failure_wraps_without_leaking_key(
    tmp_path: Path,
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={"error": {"message": f"upstream saw {FAKE_KEY}"}},
        )

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as sdk_client:
            tool = DeepSeekSearchTool(
                make_settings(tmp_path, api_key=FAKE_KEY),
                client=sdk_client,
            )
            await tool.search_web("DeepSeek")

    with pytest.raises(SearchToolError) as caught:
        asyncio.run(scenario())

    assert str(caught.value) == "搜索服务暂时不可用"
    assert FAKE_KEY not in str(caught.value)
    assert caught.value.__cause__ is None


def test_loop_executes_tool_calls_and_deduplicates_sources() -> None:
    model = ScriptedAgentModel(
        [
            ModelTurn(
                tool_calls=[
                    search_call("DeepSeek 发布", count=2, call_id="call_1")
                ]
            ),
            ModelTurn(
                tool_calls=[
                    search_call("DeepSeek 评测", count=3, call_id="call_2")
                ]
            ),
            ModelTurn(content="整理后的回答"),
        ]
    )
    search = FakeSearchTool(
        results={
            "DeepSeek 发布": [
                {
                    "title": "官方发布",
                    "url": "https://Example.test/news#first",
                    "summary": "s1",
                },
                {
                    "title": "另一篇",
                    "url": "https://example.test/review",
                    "summary": "s2",
                },
            ],
            "DeepSeek 评测": [
                {
                    "title": "重复的官方发布",
                    "url": "https://example.test/news/#later",
                    "summary": "duplicate",
                },
                {
                    "title": "第三篇",
                    "url": "https://example.test/other",
                    "summary": "s3",
                },
            ],
        }
    )
    loop = AgentLoop(model, search)

    result = asyncio.run(
        loop.run([{"role": "user", "content": "查一下 DeepSeek"}])
    )

    assert result.reply == "整理后的回答"
    assert result.steps == [
        {"type": "search", "query": "DeepSeek 发布", "count": 2},
        {"type": "search", "query": "DeepSeek 评测", "count": 2},
    ]
    assert result.sources == [
        {
            "title": "官方发布",
            "url": "https://Example.test/news#first",
        },
        {"title": "另一篇", "url": "https://example.test/review"},
        {"title": "第三篇", "url": "https://example.test/other"},
    ]
    assert search.calls == [("DeepSeek 发布", 2), ("DeepSeek 评测", 3)]
    assert len(model.calls) == 3
    assert model.calls[0]["tool_choice"] == "auto"
    assert model.calls[0]["tools"][0]["function"]["name"] == "search_web"
    second_messages = model.calls[1]["messages"]
    assert second_messages[1]["role"] == "assistant"
    assert second_messages[1]["tool_calls"][0]["id"] == "call_1"
    assert second_messages[2]["role"] == "tool"
    assert second_messages[2]["tool_call_id"] == "call_1"
    tool_payload = json.loads(second_messages[2]["content"])
    assert tool_payload["results"][0]["title"] == "官方发布"


def test_loop_stops_after_five_rounds_and_forces_no_tool_answer() -> None:
    turns: list[object] = [
        ModelTurn(
            tool_calls=[
                search_call(f"第 {index} 轮", call_id=f"call_{index}")
            ]
        )
        for index in range(1, MAX_TOOL_ROUNDS + 1)
    ]
    turns.append(ModelTurn(content="五轮后的无工具最终回答"))
    model = ScriptedAgentModel(turns)
    search = FakeSearchTool(
        results={
            f"第 {index} 轮": [
                {
                    "title": f"来源 {index}",
                    "url": f"https://example.test/{index}",
                    "summary": "summary",
                }
            ]
            for index in range(1, MAX_TOOL_ROUNDS + 1)
        }
    )
    loop = AgentLoop(model, search)

    result = asyncio.run(
        loop.run([{"role": "user", "content": "多轮搜索"}])
    )

    assert result.reply == "五轮后的无工具最终回答"
    assert len(model.calls) == 1 + MAX_TOOL_ROUNDS
    assert [call["tool_choice"] for call in model.calls] == [
        "auto",
        "auto",
        "auto",
        "auto",
        "auto",
        "none",
    ]
    assert len(search.calls) == MAX_TOOL_ROUNDS == 5
    assert len(result.steps) == MAX_TOOL_ROUNDS
    assert len(result.sources) == MAX_TOOL_ROUNDS
    assert model.calls[-1]["messages"][-1]["role"] == "tool"

    with pytest.raises(ValueError):
        AgentLoop(model, search, max_rounds=6)


def test_loop_returns_tool_errors_for_unknown_tool_and_bad_arguments() -> None:
    model = ScriptedAgentModel(
        [
            ModelTurn(
                tool_calls=[
                    ModelToolCall("bad_1", "unknown_tool", "{}"),
                    ModelToolCall(
                        "bad_2", "search_web", '{"query": "   "}'
                    ),
                    ModelToolCall("bad_3", "search_web", "{not json"),
                ]
            ),
            ModelTurn(content="参数有误，但我可以继续回答"),
        ]
    )
    search = FakeSearchTool()

    result = asyncio.run(
        AgentLoop(model, search).run(
            [{"role": "user", "content": "试一试错误工具"}]
        )
    )

    assert result.reply == "参数有误，但我可以继续回答"
    assert result.steps == []
    assert result.sources == []
    assert search.calls == []
    tool_messages = model.calls[1]["messages"][-3:]
    assert [
        json.loads(message["content"])["error"]["code"]
        for message in tool_messages
    ] == ["unknown_tool", "invalid_arguments", "invalid_arguments"]
    assert [message["tool_call_id"] for message in tool_messages] == [
        "bad_1",
        "bad_2",
        "bad_3",
    ]


def test_agent_endpoint_returns_and_persists_steps_and_sources(
    tmp_path: Path,
) -> None:
    model = ScriptedAgentModel(
        [
            ModelTurn(
                tool_calls=[
                    search_call(
                        "DeepSeek V4", count=2, call_id="call_1"
                    )
                ]
            ),
            ModelTurn(content="根据搜索结果，DeepSeek V4 已经发布。"),
        ]
    )
    results = [
        {
            "title": "官方发布",
            "url": "https://example.test/v4",
            "summary": "官方摘要",
        },
        {
            "title": "媒体解读",
            "url": "https://example.test/review",
            "summary": "媒体摘要",
        },
    ]
    search = FakeSearchTool(results={"DeepSeek V4": results})
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=model,
        search_tool=search,
    )

    with TestClient(app) as client:
        response = client.post(
            "/agent",
            json={
                "session_id": "agent-1",
                "message": "最新的 DeepSeek 模型是什么？",
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload == {
            "session_id": "agent-1",
            "reply": "根据搜索结果，DeepSeek V4 已经发布。",
            "steps": [
                {
                    "type": "search",
                    "query": "DeepSeek V4",
                    "count": 2,
                }
            ],
            "sources": [
                {"title": "官方发布", "url": "https://example.test/v4"},
                {
                    "title": "媒体解读",
                    "url": "https://example.test/review",
                },
            ],
        }

        history = client.get("/sessions/agent-1/messages").json()
        messages = history["messages"]
        assert [
            (message["role"], message["content"]) for message in messages
        ] == [
            ("user", "最新的 DeepSeek 模型是什么？"),
            ("assistant", "根据搜索结果，DeepSeek V4 已经发布。"),
        ]
        assert messages[1]["steps"] == payload["steps"]
        assert messages[1]["sources"] == payload["sources"]
        assert [
            session["id"]
            for session in client.get("/sessions").json()["sessions"]
        ] == ["agent-1"]

    assert model.closed is True
    assert search.closed is True
    assert model.calls[0]["messages"][0]["role"] == "system"
    assert model.calls[0]["messages"][1] == {
        "role": "user",
        "content": "最新的 DeepSeek 模型是什么？",
    }
    assert search.calls == [("DeepSeek V4", 2)]


def test_agent_empty_message_returns_400_without_call_or_writes(
    tmp_path: Path,
) -> None:
    model = ScriptedAgentModel([])
    search = FakeSearchTool()
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=model,
        search_tool=search,
    )

    with TestClient(app) as client:
        response = client.post(
            "/agent", json={"session_id": "s1", "message": "   "}
        )
        assert response.status_code == 400
        assert response.json() == {"detail": "消息不能为空"}
        assert client.get("/sessions").json() == {"sessions": []}

    assert model.calls == []
    assert search.calls == []


def test_agent_missing_key_returns_503_without_network(
    tmp_path: Path,
) -> None:
    search = FakeSearchTool()
    app = create_app(
        settings=make_settings(tmp_path), search_tool=search
    )

    with TestClient(app) as client:
        response = client.post(
            "/agent", json={"session_id": "s1", "message": "没有 Key"}
        )
        assert response.status_code == 503
        assert response.json() == {"detail": "模型服务未配置"}
        history = client.get("/sessions/s1/messages").json()
        assert [message["role"] for message in history["messages"]] == [
            "user"
        ]

    assert search.calls == []


def test_agent_model_failure_returns_safe_502_and_keeps_user(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    model = ScriptedAgentModel(
        [RuntimeError(f"provider exploded with key={FAKE_KEY}")]
    )
    search = FakeSearchTool()
    app = create_app(
        settings=make_settings(tmp_path, api_key=FAKE_KEY),
        model_client=model,
        search_tool=search,
    )

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        response = client.post(
            "/agent", json={"session_id": "s1", "message": "上游会失败"}
        )
        assert response.status_code == 502
        assert response.json() == {"detail": "模型服务暂时不可用"}
        assert FAKE_KEY not in response.text
        assert FAKE_KEY not in caplog.text
        history = client.get("/sessions/s1/messages").json()
        assert [
            (message["role"], message["content"])
            for message in history["messages"]
        ] == [("user", "上游会失败")]

    assert search.calls == []


def test_agent_degrades_on_search_failure_without_leaking_key(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    model = ScriptedAgentModel(
        [
            ModelTurn(
                tool_calls=[
                    search_call("会失败的搜索", call_id="call_1")
                ]
            ),
            ModelTurn(content="搜索暂时不可用，我先基于已有知识回答。"),
        ]
    )
    search = FakeSearchTool(
        error=RuntimeError(f"search exploded with key={FAKE_KEY}")
    )
    app = create_app(
        settings=make_settings(tmp_path, api_key=FAKE_KEY),
        model_client=model,
        search_tool=search,
    )

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        response = client.post(
            "/agent", json={"session_id": "s1", "message": "搜索失败怎么办"}
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["reply"] == "搜索暂时不可用，我先基于已有知识回答。"
        assert payload["steps"] == [
            {"type": "search", "query": "会失败的搜索", "count": 0}
        ]
        assert payload["sources"] == []
        assert FAKE_KEY not in response.text
        assert FAKE_KEY not in caplog.text
        history = client.get("/sessions/s1/messages").json()["messages"]
        assert history[1]["steps"] == payload["steps"]
        assert history[1]["sources"] == []

    tool_message = model.calls[1]["messages"][-1]
    tool_payload = json.loads(tool_message["content"])
    assert tool_payload == {
        "error": {
            "code": "search_failed",
            "message": "搜索服务暂时不可用",
        }
    }
    assert FAKE_KEY not in tool_message["content"]
