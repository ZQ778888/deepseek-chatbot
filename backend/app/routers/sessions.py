from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.dependencies import get_chat_service
from app.schemas import (
    ErrorResponse,
    MessageListResponse,
    SessionListResponse,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("", response_model=SessionListResponse)
def list_sessions(
    service: ChatService = Depends(get_chat_service),
) -> SessionListResponse:
    return SessionListResponse(sessions=service.list_sessions())


@router.get(
    "/{session_id}/messages",
    response_model=MessageListResponse,
    responses={404: {"model": ErrorResponse}},
)
def list_messages(
    session_id: str,
    keyword: Optional[str] = Query(default=None),
    service: ChatService = Depends(get_chat_service),
) -> MessageListResponse:
    messages = service.list_messages(session_id, keyword)
    return MessageListResponse(session_id=session_id, messages=messages)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ErrorResponse}},
)
def delete_session(
    session_id: str,
    service: ChatService = Depends(get_chat_service),
) -> Response:
    service.delete_session(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
