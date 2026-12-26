from __future__ import annotations

from app.agent.loop import AgentLoop
from app.agent.search_tool import SearchTool
from app.db import Database
from app.schemas import AgentResponse
from app.services.chat_service import ChatService
from app.services.model_client import AgentModel

AGENT_SYSTEM_PROMPT = (
    "你是一个可以调用 search_web 的助手。"
    "当问题需要最新信息或事实依据时，请先调用 search_web，"
    "并根据返回的结果回答。"
    "回答中请引用来源标题或链接，不要编造来源。"
    "如果工具返回 error，请如实说明搜索失败，"
    "并基于已有知识谨慎回答。"
)


class AgentService:
    """编排用户消息持久化、Agent 循环与带步骤/来源的助手消息持久化。"""

    def __init__(
        self,
        database: Database,
        model: AgentModel,
        search_tool: SearchTool,
    ) -> None:
        self._chat = ChatService(database, model)
        self._loop = AgentLoop(model, search_tool)

    async def run(self, session_id: str, message: str) -> AgentResponse:
        history = self._chat.start_user_turn(session_id, message)
        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            *history,
        ]
        result = await self._loop.run(messages)
        self._chat.save_assistant(
            session_id,
            result.reply,
            steps=result.steps,
            sources=result.sources,
        )
        return AgentResponse(
            session_id=session_id,
            reply=result.reply,
            steps=result.steps,
            sources=result.sources,
        )
