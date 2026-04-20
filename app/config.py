"""Application configuration loader.

Format: INI file at `data/config.ini`. Structure:

    [app]
    language = ru
    timezone = Europe/Moscow

    [telegram]
    bot_token = ...

    [ai]
    provider = openai         ; openai | stub
    openai_api_key = ...
    openai_base_url = https://api.openai.com/v1
    openai_model = gpt-4.1-mini
    confidence_auto = 0.85
    confidence_ask = 0.50

    [reminders]
    preset = default          ; fast | default | slow | custom

    [logging]
    level = INFO

All fields can be overridden via environment variables with prefix `FORSMARTY_`:
    FORSMARTY_TELEGRAM__BOT_TOKEN, FORSMARTY_AI__PROVIDER, ...
"""
from __future__ import annotations

import configparser
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.paths import CONFIG_PATH


class AppSection(BaseModel):
    language: Literal["ru", "en"] = "ru"
    timezone: str = "Europe/Moscow"


class TelegramSection(BaseModel):
    bot_token: str

    @field_validator("bot_token")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v or v.strip() in {"", "replace-me", "REPLACE_ME"}:
            raise ValueError("BOT_TOKEN is required — set it in data/config.ini or via the setup wizard")
        return v.strip()


class AiSection(BaseModel):
    provider: Literal["openai", "stub"] = "openai"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4.1-mini"
    confidence_auto: float = Field(default=0.85, ge=0.0, le=1.0)
    confidence_ask: float = Field(default=0.50, ge=0.0, le=1.0)


class RemindersSection(BaseModel):
    preset: Literal["fast", "default", "slow", "custom"] = "default"
    # custom preset fields (optional)
    touch_1_minutes: int | None = None
    touch_2_hours: int | None = None
    touch_author_hours: int | None = None


class LoggingSection(BaseModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class Settings(BaseSettings):
    """Root settings aggregating all sections."""

    model_config = SettingsConfigDict(
        env_prefix="FORSMARTY_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app: AppSection = Field(default_factory=AppSection)
    telegram: TelegramSection
    ai: AiSection = Field(default_factory=AiSection)
    reminders: RemindersSection = Field(default_factory=RemindersSection)
    logging: LoggingSection = Field(default_factory=LoggingSection)


def load_from_ini(path: Path = CONFIG_PATH) -> Settings:
    """Read config.ini and return a validated Settings instance.

    Raises FileNotFoundError if the config doesn't exist yet — caller should
    trigger the first-run wizard (see `app.ui_setup.wizard`).
    """
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")

    data: dict[str, dict[str, str | float | int]] = {
        section: dict(parser.items(section)) for section in parser.sections()
    }

    # `[ai]` floats need conversion — configparser returns strings.
    if "ai" in data:
        for key in ("confidence_auto", "confidence_ask"):
            if key in data["ai"]:
                data["ai"][key] = float(data["ai"][key])  # type: ignore[arg-type]

    if "reminders" in data:
        for key in ("touch_1_minutes", "touch_2_hours", "touch_author_hours"):
            if key in data["reminders"]:
                data["reminders"][key] = int(data["reminders"][key])  # type: ignore[arg-type]

    return Settings(**data)  # type: ignore[arg-type]


def dump_to_ini(settings: Settings, path: Path = CONFIG_PATH) -> None:
    """Persist settings back to config.ini — used by the wizard."""
    parser = configparser.ConfigParser()
    for section_name in ("app", "telegram", "ai", "reminders", "logging"):
        section = getattr(settings, section_name)
        parser[section_name] = {
            key: str(value)
            for key, value in section.model_dump().items()
            if value is not None
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        parser.write(fh)
