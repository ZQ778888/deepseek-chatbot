from __future__ import annotations

from fastapi import Request

from app.services.agent_service import AgentService
from app.services.chat_service import ChatService


def get_chat_service(request: Request) -> ChatService:
    state = request.app.state
    return ChatService(state.database, state.model_client)


def get_agent_service(request: Request) -> AgentService:
    state = request.app.state
    return AgentService(
        state.database, state.model_client, state.search_tool
    )
