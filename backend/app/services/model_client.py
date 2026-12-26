from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, cast

from openai import AsyncOpenAI

from app.config import Settings


class ModelClientError(Exception):
    """模型客户端错误的公共基类。"""


class ModelNotConfiguredError(ModelClientError):
    """未配置 CHATBOT_API_KEY，或配置为空。"""


class UpstreamModelError(ModelClientError):
    """上游模型超时、断连、限流或返回空内容。"""


@dataclass(frozen=True)
class ModelToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ModelTurn:
    content: Optional[str] = None
    tool_calls: list[ModelToolCall] = field(default_factory=list)


class ChatModel(Protocol):
    """ChatService 依赖的最小模型接口，测试可注入假实现。"""

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        ...

    def stream(
        self, messages: Sequence[dict[str, Any]]
    ) -> AsyncIterator[str]:
        ...

    async def aclose(self) -> None:
        ...


class AgentModel(ChatModel, Protocol):
    """Agent 循环额外需要的工具调用能力。"""

    async def complete_with_tools(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        tool_choice: str = "auto",
    ) -> ModelTurn:
        ...


class DeepSeekChatClient:
    """基于 OpenAI 兼容接口的真实客户端；未配置 Key 时在调用阶段报 503。"""

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.chatbot_api_key
        self._base_url = settings.chatbot_base_url
        self._model = settings.chatbot_model
        self._timeout = settings.chatbot_timeout_seconds
        self._client: Optional[AsyncOpenAI] = None

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            secret = (
                self._api_key.get_secret_value().strip()
                if self._api_key is not None
                else ""
            )
            if not secret:
                raise ModelNotConfiguredError("model API key is not configured")
            self._client = AsyncOpenAI(
                api_key=secret,
                base_url=self._base_url,
                timeout=self._timeout,
                max_retries=1,
            )
        return self._client

    @staticmethod
    def _payload(
        messages: Sequence[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return [dict(message) for message in messages]

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=self._model,
                messages=cast(Any, self._payload(messages)),
            )
            content = (
                response.choices[0].message.content
                if response.choices
                else None
            )
        except ModelClientError:
            raise
        except Exception:
            raise UpstreamModelError("模型服务暂时不可用") from None
        if not isinstance(content, str) or not content.strip():
            raise UpstreamModelError("模型服务暂时不可用")
        return content

    @staticmethod
    def _turn_from_response(response: Any) -> ModelTurn:
        if not response.choices:
            raise UpstreamModelError("模型服务暂时不可用")
        message = response.choices[0].message
        content = (
            message.content if isinstance(message.content, str) else None
        )
        tool_calls: list[ModelToolCall] = []
        for raw in getattr(message, "tool_calls", None) or []:
            function = getattr(raw, "function", None)
            call_id = getattr(raw, "id", None)
            name = getattr(function, "name", None)
            arguments = getattr(function, "arguments", None)
            if (
                not isinstance(call_id, str)
                or not call_id
                or not isinstance(name, str)
                or not name
                or not isinstance(arguments, str)
            ):
                raise UpstreamModelError("模型服务暂时不可用")
            tool_calls.append(
                ModelToolCall(
                    id=call_id, name=name, arguments=arguments
                )
            )
        if not tool_calls and (not content or not content.strip()):
            raise UpstreamModelError("模型服务暂时不可用")
        return ModelTurn(content=content, tool_calls=tool_calls)

    async def complete_with_tools(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        tool_choice: str = "auto",
    ) -> ModelTurn:
        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=self._model,
                messages=cast(Any, self._payload(messages)),
                tools=cast(Any, list(tools)),
                tool_choice=tool_choice,
            )
            return self._turn_from_response(response)
        except ModelClientError:
            raise
        except Exception:
            raise UpstreamModelError("模型服务暂时不可用") from None

    async def stream(
        self, messages: Sequence[dict[str, Any]]
    ) -> AsyncIterator[str]:
        response: Any = None
        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=self._model,
                messages=cast(Any, self._payload(messages)),
                stream=True,
            )
            async for chunk in response:
                if not chunk.choices:
                    continue
                content = chunk.choices[0].delta.content
                if isinstance(content, str) and content:
                    yield content
        except ModelClientError:
            raise
        except Exception:
            raise UpstreamModelError("模型服务暂时不可用") from None
        finally:
            if response is not None:
                try:
                    await response.close()
                except Exception:
                    pass

    async def aclose(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            await client.close()
