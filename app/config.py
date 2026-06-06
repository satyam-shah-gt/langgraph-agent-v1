from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"

    database_url: str = Field(
        default="postgresql+asyncpg://langgraph_user:langgraph123@localhost:5433/test1_langgraph"
    )
    alembic_database_url: str = Field(
        default="postgresql+psycopg2://langgraph_user:langgraph123@localhost:5433/test1_langgraph"
    )

    openai_api_key: str = "sk-replace-me"
    llm_model: str = "gpt-5.4-mini-2026-03-17"
    use_mock_llm: bool = False

    checkpoint_schema: str = "langgraph_checkpoints"

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
