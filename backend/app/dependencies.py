from __future__ import annotations

from fastapi import Request

from app.services.chat_service import ChatService


def get_chat_service(request: Request) -> ChatService:
    state = request.app.state
    return ChatService(state.database, state.model_client)
