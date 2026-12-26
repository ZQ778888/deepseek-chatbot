from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    """应用配置；API Key 仅由 CHATBOT_API_KEY 环境变量提供。"""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    chatbot_api_key: Optional[SecretStr] = Field(
        default=None,
        alias="CHATBOT_API_KEY",
        repr=False,
    )
    chatbot_base_url: str = "https://api.deepseek.com"
    chatbot_model: str = "deepseek-chat"
    chatbot_search_url: str = "https://api.deepseek.com/v1/tools/search"
    chatbot_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    chatbot_db_path: Path = DATA_DIR / "chatbot.db"

    @field_validator("chatbot_db_path", mode="after")
    @classmethod
    def _resolve_db_path(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return (BACKEND_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    """返回进程级配置单例；测试可直接构造 Settings 覆盖。"""
    return Settings()
