"""Фабрика TaskDetector — выбирает реализацию по настройкам."""
from __future__ import annotations

from app.config import Settings
from app.infrastructure.ai.detector import StubTaskDetector, TaskDetector
from app.infrastructure.ai.openai_detector import (
    OpenAITaskDetector,
    create_openai_client,
)


def build_detector(settings: Settings) -> TaskDetector:
    if settings.ai.provider == "openai" and settings.ai.openai_api_key:
        client = create_openai_client(
            api_key=settings.ai.openai_api_key,
            base_url=settings.ai.openai_base_url,
        )
        return OpenAITaskDetector(client=client, model=settings.ai.openai_model)
    return StubTaskDetector()
