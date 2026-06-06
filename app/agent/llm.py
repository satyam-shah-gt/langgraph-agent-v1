"""LLM factory. Keep all model selection in one place."""
from functools import lru_cache

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from app.config import settings


@lru_cache
def get_llm(temperature: float = 0.0) -> BaseChatModel:
    if settings.use_mock_llm:
        from app.agent.mock_llm import MockChatModel

        return MockChatModel(responses=[])
    return ChatOpenAI(
        model=settings.llm_model,
        temperature=temperature,
        api_key=settings.openai_api_key,
    )
