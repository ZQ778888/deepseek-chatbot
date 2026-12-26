from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.schemas import AgentResponse, ChatRequest, ErrorResponse

router = APIRouter(tags=["agent"])


@router.post(
    "/agent",
    responses={503: {"model": ErrorResponse}},
    summary="Agent 占位接口（第 3 阶段实现工具调用）",
)
async def agent_placeholder(payload: ChatRequest) -> AgentResponse:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Agent 功能尚未启用",
    )
