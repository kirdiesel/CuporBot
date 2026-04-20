"""OpenAI-совместимый детектор задач v2 (batch + context).

Возвращает DetectionBatch. Если LLM вернул старый формат (один объект
без поля `tasks`), оборачиваем в батч.
При любой ошибке (сеть, валидация) — пустой батч с rationale.
"""
from __future__ import annotations

import json
from pathlib import Path

import structlog
from openai import AsyncOpenAI

from app.infrastructure.ai.schemas import (
    DetectionBatch,
    DetectionRequest,
    DetectionResult,
)


log = structlog.get_logger(__name__)

_PROMPT_PATH = Path(__file__).parent / "prompts" / "detect_task_v2.txt"
_PROMPT_VERSION = "detect_task_v2"


class OpenAITaskDetector:
    prompt_version = _PROMPT_VERSION

    def __init__(
        self, *, client: AsyncOpenAI, model: str, request_timeout: float = 20.0,
    ) -> None:
        self._client = client
        self.model_name = model
        self._timeout = request_timeout
        self._system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    async def detect(self, request: DetectionRequest) -> DetectionBatch:
        user_payload = _build_user_payload(request)
        try:
            response = await self._client.chat.completions.create(
                model=self.model_name,
                temperature=0.2,
                timeout=self._timeout,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": self._system_prompt},
                    {"role": "user", "content": user_payload},
                ],
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("ai.openai.request_failed", error=str(exc))
            return DetectionBatch(tasks=[], rationale_short="openai_error")

        try:
            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)
            return _coerce_batch(parsed)
        except Exception as exc:  # noqa: BLE001
            log.warning("ai.openai.parse_failed", error=str(exc))
            return DetectionBatch(tasks=[], rationale_short="parse_error")


def _coerce_batch(data: dict) -> DetectionBatch:
    """Принимает и новый формат (tasks:[...]), и старый (плоский объект)."""
    if "tasks" in data and isinstance(data["tasks"], list):
        return DetectionBatch.model_validate(data)
    # fallback: LLM вернула один объект
    try:
        task = DetectionResult.model_validate(data)
    except Exception:
        return DetectionBatch(tasks=[], rationale_short="parse_error")
    if not task.is_task:
        return DetectionBatch(tasks=[], rationale_short="not_task_fallback")
    return DetectionBatch(tasks=[task], rationale_short="single_fallback")


def _build_user_payload(req: DetectionRequest) -> str:
    participants = [
        {"username": c.username, "full_name": c.full_name}
        for c in req.known_participants if c.username or c.full_name
    ]
    soft = [
        {"username": s.username, "full_name": s.full_name, "weight": s.weight}
        for s in req.soft_signals
    ]
    context = [
        {
            "telegram_message_id": m.telegram_message_id,
            "author_username": m.author_username,
            "author_full_name": m.author_full_name,
            "text": m.text[:500],
            "minutes_ago": m.minutes_ago,
        }
        for m in req.context_window
    ]
    payload = {
        "chat_id": req.chat_id,
        "message_id": req.message_id,
        "author_username": req.author_username,
        "author_full_name": req.author_full_name,
        "text": req.text,
        "reply_text": req.reply_text,
        "reply_author_username": req.reply_author_username,
        "reply_author_full_name": req.reply_author_full_name,
        "known_participants": participants,
        "soft_signals": soft,
        "context_window": context,
        "chat_timezone": req.chat_timezone,
        "now_in_chat_tz": req.now_in_chat_tz.strftime("%Y-%m-%d %H:%M:%S %A"),
    }
    return json.dumps(payload, ensure_ascii=False)


def create_openai_client(*, api_key: str, base_url: str) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=api_key, base_url=base_url)
