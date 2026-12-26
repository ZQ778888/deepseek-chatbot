from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional, Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.config import Settings, get_settings

SEARCH_TIMEOUT_SECONDS = 30.0
DEFAULT_RESULT_COUNT = 3
MAX_RESULT_COUNT = 5
MAX_TITLE_CHARS = 200
MAX_SUMMARY_CHARS = 500
MAX_URL_CHARS = 2048
MAX_QUERY_CHARS = 10000


class SearchToolError(Exception):
    """搜索适配器的可预期错误；对外只使用固定文案。"""


class SearchTool(Protocol):
    async def search_web(
        self, query: str, count: Optional[int] = None
    ) -> list[dict[str, str]]:
        ...

    async def aclose(self) -> None:
        ...


def canonical_url_key(url: str) -> Optional[str]:
    """返回 http(s) URL 的规范化去重键；忽略片段、主机大小写和末尾斜杠。"""
    stripped = url.strip()
    if not stripped or len(stripped) > MAX_URL_CHARS:
        return None
    try:
        parts = urlsplit(stripped)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), path, parts.query, "")
    )


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _validated_query(query: str) -> str:
    if not isinstance(query, str) or not query.strip():
        raise SearchToolError("search query must not be blank")
    text = query.strip()
    if len(text) > MAX_QUERY_CHARS:
        raise SearchToolError("search query is too long")
    return text


def _bounded_count(count: Optional[int]) -> int:
    if count is None:
        return DEFAULT_RESULT_COUNT
    if isinstance(count, bool) or not isinstance(count, int):
        raise SearchToolError("search count must be an integer")
    return max(1, min(count, MAX_RESULT_COUNT))


def _select_results(
    raw_results: list[Any], limit: int
) -> list[dict[str, str]]:
    selected: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_results:
        if len(selected) >= limit:
            break
        if not isinstance(item, Mapping):
            continue
        title = item.get("title")
        url = item.get("url")
        if not isinstance(title, str) or not title.strip():
            continue
        if not isinstance(url, str):
            continue
        key = canonical_url_key(url)
        if key is None or key in seen:
            continue
        summary = item.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            snippet = item.get("snippet")
            summary = snippet if isinstance(snippet, str) else ""
        seen.add(key)
        selected.append(
            {
                "title": _clip(title.strip(), MAX_TITLE_CHARS),
                "url": url.strip(),
                "summary": _clip(summary.strip(), MAX_SUMMARY_CHARS),
            }
        )
    return selected


class DeepSeekSearchTool:
    """调用 DeepSeek Search API 的适配器；HTTP client 可注入以便离线测试。"""

    def __init__(
        self,
        settings: Settings,
        *,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._api_key = settings.chatbot_api_key
        self._search_url = settings.chatbot_search_url
        self._client = client
        self._owns_client = client is None

    def _secret(self) -> str:
        if self._api_key is None:
            raise SearchToolError("search API key is not configured")
        secret = self._api_key.get_secret_value().strip()
        if not secret:
            raise SearchToolError("search API key is not configured")
        return secret

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(SEARCH_TIMEOUT_SECONDS)
            )
            self._owns_client = True
        return self._client

    async def search_web(
        self, query: str, count: Optional[int] = None
    ) -> list[dict[str, str]]:
        query_text = _validated_query(query)
        limit = _bounded_count(count)
        secret = self._secret()
        client = self._get_client()
        try:
            response = await client.post(
                self._search_url,
                json={"type": "text", "query": query_text, "count": limit},
                headers={"Authorization": f"Bearer {secret}"},
                timeout=SEARCH_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            raise SearchToolError("搜索服务暂时不可用") from None
        if not isinstance(payload, dict) or not isinstance(
            payload.get("results"), list
        ):
            raise SearchToolError("搜索服务暂时不可用")
        return _select_results(payload["results"], limit)

    async def aclose(self) -> None:
        client = self._client
        try:
            if client is not None and self._owns_client:
                await client.aclose()
        finally:
            self._client = None


async def search_web(
    query: str,
    count: Optional[int] = None,
    *,
    settings: Optional[Settings] = None,
) -> list[dict[str, str]]:
    """模块级便捷入口，便于直接调用或替换为 mock。"""
    tool = DeepSeekSearchTool(settings or get_settings())
    try:
        return await tool.search_web(query, count)
    finally:
        await tool.aclose()
