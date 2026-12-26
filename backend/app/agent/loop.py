from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from app.agent.search_tool import SearchTool, canonical_url_key
from app.services.model_client import (
    AgentModel,
    ModelClientError,
    ModelToolCall,
    ModelTurn,
    UpstreamModelError,
)

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5
SEARCH_TOOL_NAME = "search_web"
SEARCH_WEB_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": SEARCH_TOOL_NAME,
        "description": "搜索网页以获取最新信息，返回标题、链接和摘要。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "简洁、明确的网页搜索关键词。",
                },
                "count": {
                    "type": "integer",
                    "description": "期望的结果数，范围 1 到 5，默认 3。",
                    "minimum": 1,
                    "maximum": 5,
                },
            },
            "required": ["query"],
        },
    },
}


@dataclass
class AgentLoopResult:
    reply: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)


class AgentLoop:
    """执行有界工具调用循环；最多 5 轮，之后强制 tool_choice=none。"""

    def __init__(
        self,
        model: AgentModel,
        search_tool: SearchTool,
        *,
        max_rounds: int = MAX_TOOL_ROUNDS,
    ) -> None:
        if not 1 <= max_rounds <= MAX_TOOL_ROUNDS:
            raise ValueError("max_rounds must be between 1 and 5")
        self._model = model
        self._search_tool = search_tool
        self._max_rounds = max_rounds

    @staticmethod
    def _require_reply(content: Optional[str]) -> str:
        if not isinstance(content, str) or not content.strip():
            raise UpstreamModelError("模型服务暂时不可用")
        return content

    @staticmethod
    def _assistant_message(turn: ModelTurn) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": turn.content,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": call.arguments,
                    },
                }
                for call in turn.tool_calls
            ],
        }

    @staticmethod
    def _tool_error(code: str, message: str) -> str:
        payload = {"error": {"code": code, "message": message}}
        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def _parse_search_args(
        call: ModelToolCall,
    ) -> Optional[tuple[str, Optional[int]]]:
        try:
            arguments = json.loads(call.arguments or "{}")
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(arguments, dict):
            return None
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return None
        count = arguments.get("count")
        if count is not None and (
            isinstance(count, bool) or not isinstance(count, int)
        ):
            return None
        return query.strip(), count

    async def _call_model(
        self, messages: list[dict[str, Any]], tool_choice: str
    ) -> ModelTurn:
        try:
            return await self._model.complete_with_tools(
                messages,
                [SEARCH_WEB_TOOL],
                tool_choice=tool_choice,
            )
        except ModelClientError:
            raise
        except Exception:
            logger.warning("Agent model call failed")
            raise UpstreamModelError("模型服务暂时不可用") from None

    async def _execute_tool_call(
        self,
        call: ModelToolCall,
        steps: list[dict[str, Any]],
        sources: list[dict[str, str]],
        seen_urls: set[str],
    ) -> str:
        if call.name != SEARCH_TOOL_NAME:
            return self._tool_error("unknown_tool", "不支持的工具")
        parsed = self._parse_search_args(call)
        if parsed is None:
            return self._tool_error(
                "invalid_arguments", "search_web 参数不合法"
            )
        query, count = parsed
        step: dict[str, Any] = {
            "type": "search",
            "query": query,
            "count": 0,
        }
        steps.append(step)
        try:
            results = await self._search_tool.search_web(query, count)
        except Exception:
            logger.warning("Tool search_web failed")
            return self._tool_error(
                "search_failed", "搜索服务暂时不可用"
            )
        if not isinstance(results, list):
            logger.warning("Tool search_web returned an invalid result")
            return self._tool_error(
                "search_failed", "搜索服务暂时不可用"
            )
        clean_results: list[dict[str, str]] = []
        for item in results:
            if not isinstance(item, Mapping):
                continue
            title = item.get("title")
            url = item.get("url")
            summary = item.get("summary", "")
            if not isinstance(title, str) or not title.strip():
                continue
            if not isinstance(url, str):
                continue
            key = canonical_url_key(url)
            if key is None:
                continue
            if not isinstance(summary, str):
                summary = ""
            clean_results.append(
                {"title": title, "url": url.strip(), "summary": summary}
            )
            if key not in seen_urls:
                seen_urls.add(key)
                sources.append({"title": title, "url": url.strip()})
        step["count"] = len(clean_results)
        return json.dumps(
            {"results": clean_results}, ensure_ascii=False
        )

    async def run(
        self, messages: Sequence[Mapping[str, Any]]
    ) -> AgentLoopResult:
        working: list[dict[str, Any]] = [
            dict(message) for message in messages
        ]
        steps: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for _ in range(self._max_rounds):
            turn = await self._call_model(working, "auto")
            if not turn.tool_calls:
                return AgentLoopResult(
                    self._require_reply(turn.content), steps, sources
                )
            working.append(self._assistant_message(turn))
            for call in turn.tool_calls:
                content = await self._execute_tool_call(
                    call, steps, sources, seen_urls
                )
                working.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": content,
                    }
                )
        forced = await self._call_model(working, "none")
        reply = self._require_reply(forced.content)
        return AgentLoopResult(reply, steps, sources)
