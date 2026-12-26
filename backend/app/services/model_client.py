from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any, Optional, Protocol, cast

from openai import AsyncOpenAI

from app.config import Settings


class ModelClientError(Exception):
    """模型客户端错误的公共基类。"""


class ModelNotConfiguredError(ModelClientError):
    """未配置 CHATBOT_API_KEY，或配置为空。"""


class UpstreamModelError(ModelClientError):
    """上游模型超时、断连、限流或返回空内容。"""


class ChatModel(Protocol):
    """ChatService 依赖的最小模型接口，测试可注入假实现。"""

    async def complete(self, messages: Sequence[dict[str, str]]) -> str:
        ...

    def stream(
        self, messages: Sequence[dict[str, str]]
    ) -> AsyncIterator[str]:
        ...

    async def aclose(self) -> None:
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
        messages: Sequence[dict[str, str]]
    ) -> list[dict[str, Any]]:
        return [
            {"role": message["role"], "content": message["content"]}
            for message in messages
        ]

    async def complete(self, messages: Sequence[dict[str, str]]) -> str:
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

    async def stream(
        self, messages: Sequence[dict[str, str]]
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
