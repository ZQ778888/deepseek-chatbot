from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class ProductionModel:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        if self.fail:
            raise RuntimeError("upstream failed")
        return "API 回复"

    async def complete_with_tools(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        *,
        tool_choice: str = "auto",
    ) -> Any:
        if self.fail:
            raise RuntimeError("upstream failed")
        raise AssertionError("production routing tests do not use tools")

    async def stream(
        self, messages: Sequence[dict[str, Any]]
    ) -> AsyncIterator[str]:
        if False:
            yield ""

    async def aclose(self) -> None:
        pass


@pytest.fixture
def frontend_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><body><div id=\"app\"></div></body></html>",
        encoding="utf-8",
    )
    (dist / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")
    (assets / "app-abc.js").write_text(
        "console.log('frontend')", encoding="utf-8"
    )
    return dist


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        chatbot_db_path=tmp_path / "production.sqlite3",
    )


def make_client(
    tmp_path: Path, frontend_dist: Path, *, fail: bool = False
) -> TestClient:
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=ProductionModel(fail=fail),
        frontend_dist=frontend_dist,
    )
    return TestClient(app)


def test_spa_fallback_and_assets_are_served(
    tmp_path: Path, frontend_dist: Path
) -> None:
    with make_client(tmp_path, frontend_dist) as client:
        for path in (
            "/",
            "/chat/example-session",
            "/sessions",
            "/some/client/route",
        ):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/html")
            assert '<div id="app"></div>' in response.text
        index = client.get("/")
        assert index.headers.get("cache-control") == "no-cache"

        icon = client.get("/favicon.svg")
        assert icon.status_code == 200
        assert icon.text == "<svg></svg>"

        script = client.get("/assets/app-abc.js")
        assert script.status_code == 200
        assert "console.log('frontend')" in script.text
        assert client.get("/assets/missing.js").status_code == 404


def test_api_prefix_wins_and_unknown_api_is_json_404(
    tmp_path: Path, frontend_dist: Path
) -> None:
    with make_client(tmp_path, frontend_dist) as client:
        sessions = client.get("/api/sessions")
        assert sessions.status_code == 200
        assert sessions.json() == {"sessions": []}

        # 前端 /sessions 页面与旧根路径 API 同名，托管 dist 时根路径给 SPA。
        page = client.get("/sessions")
        assert page.status_code == 200
        assert page.headers["content-type"].startswith("text/html")

        for path in ("/api", "/api/not-a-route"):
            missing = client.get(path)
            assert missing.status_code == 404
            assert missing.headers["content-type"].startswith(
                "application/json"
            )
            assert missing.json() == {"detail": "Not Found"}
            assert '<div id="app"></div>' not in missing.text

        unknown_message = client.get("/api/sessions/missing/messages")
        assert unknown_message.status_code == 404
        assert unknown_message.json() == {"detail": "会话不存在"}


def test_api_502_is_not_swallowed_by_spa_fallback(
    tmp_path: Path, frontend_dist: Path
) -> None:
    with make_client(tmp_path, frontend_dist, fail=True) as client:
        chat = client.post(
            "/api/chat",
            json={"session_id": "s1", "message": "会失败的问题"},
        )
        agent = client.post(
            "/api/agent",
            json={"session_id": "s1", "message": "会失败的 Agent"},
        )

        assert chat.status_code == 502
        assert chat.json() == {"detail": "模型服务暂时不可用"}
        assert agent.status_code == 502
        assert agent.json() == {"detail": "模型服务暂时不可用"}
        assert '<div id="app"></div>' not in chat.text
        assert '<div id="app"></div>' not in agent.text


def test_api_chat_route_works_under_prefix(
    tmp_path: Path, frontend_dist: Path
) -> None:
    with make_client(tmp_path, frontend_dist) as client:
        response = client.post(
            "/api/chat",
            json={"session_id": "s1", "message": "你好"},
        )
        assert response.status_code == 200
        assert response.json() == {
            "session_id": "s1",
            "reply": "API 回复",
        }
        history = client.get("/api/sessions/s1/messages")
        assert [
            message["role"] for message in history.json()["messages"]
        ] == ["user", "assistant"]


def test_missing_dist_keeps_root_api_compatibility(tmp_path: Path) -> None:
    app = create_app(
        settings=make_settings(tmp_path),
        model_client=ProductionModel(),
        frontend_dist=tmp_path / "does-not-exist",
    )
    with TestClient(app) as client:
        response = client.get("/sessions")
        assert response.status_code == 200
        assert response.json() == {"sessions": []}
        assert client.get("/chat/example").status_code == 404
