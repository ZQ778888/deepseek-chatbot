from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str

    @field_validator("session_id", "message")
    @classmethod
    def _trim_text(cls, value: str) -> str:
        return value.strip()


class ChatResponse(BaseModel):
    session_id: str
    reply: str


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    updated_at: datetime


class SessionListResponse(BaseModel):
    sessions: list[SessionRead]


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    steps: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class MessageListResponse(BaseModel):
    session_id: str
    messages: list[MessageRead]


class AgentResponse(BaseModel):
    session_id: str
    reply: str
    steps: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    detail: str
