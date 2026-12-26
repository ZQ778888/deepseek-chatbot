from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import get_agent_service
from app.schemas import AgentResponse, ChatRequest, ErrorResponse
from app.services.agent_service import AgentService

router = APIRouter(tags=["agent"])

ERROR_RESPONSES = {
    400: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post(
    "/agent",
    response_model=AgentResponse,
    responses=ERROR_RESPONSES,
    summary="执行带 search_web 工具调用的 Agent 对话",
)
async def run_agent(
    request: ChatRequest,
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    return await service.run(request.session_id, request.message)
