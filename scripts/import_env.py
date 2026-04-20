"""Import v2 .env into v3 data/config.ini.

Usage:
    python scripts/import_env.py
    python scripts/import_env.py C:/path/to/.env
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from app.config import (
    AiSection,
    AppSection,
    LoggingSection,
    RemindersSection,
    Settings,
    TelegramSection,
    dump_to_ini,
)
from app.paths import CONFIG_PATH, ensure_data_dirs


KNOWN = {
    "BOT_TOKEN",
    "AI_DETECTION_PROVIDER",
    "OPENAI_API_KEY",
    "OPENAI_API_BASE",
    "OPENAI_MODEL",
    "DEFAULT_TIMEZONE",
    "APP_LANGUAGE",
    "LOW_CONFIDENCE_THRESHOLD",
    "HIGH_CONFIDENCE_THRESHOLD",
    "LOG_LEVEL",
}

IGNORED_NOTES = {
    "APP_HOST": "v3 does not expose HTTP API",
    "APP_PORT": "v3 does not expose HTTP API",
    "BOT_PARSE_MODE": "v3 always uses HTML",
    "BOT_ADMIN_TELEGRAM_IDS": "v3 has no chat-manager role (see SPEC section 2)",
    "REDIS_URL": "v3 stores FSM in local SQLite",
    "DATABASE_URL": "v3 uses data/bot.db next to EXE",
    "REMINDER_SCHEDULER_ENABLED": "scheduler is always on",
    "OPENAI_REQUEST_TIMEOUT": "will be configurable in Sprint 3",
    "APP_ENV": "replaced by LOG_LEVEL",
    "APP_DEBUG": "replaced by LOG_LEVEL=DEBUG",
}


def parse_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def find_env(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        return p if p.is_file() else None
    for c in (_REPO.parent / ".env", _REPO / ".env"):
        if c.is_file():
            return c
    return None


def main() -> int:
    ensure_data_dirs()
    env_path = find_env(sys.argv[1] if len(sys.argv) > 1 else None)
    if env_path is None:
        print("[import] .env not found. Pass it as an argument.")
        return 1

    print(f"[import] reading {env_path}")
    env = parse_env(env_path)

    token = env.get("BOT_TOKEN", "").strip()
    if not token:
        print("[import] BOT_TOKEN missing — abort")
        return 2

    provider = "openai" if env.get("AI_DETECTION_PROVIDER", "openai").lower() == "openai" else "stub"

    cfg = Settings(
        app=AppSection(
            language=env.get("APP_LANGUAGE", "ru"),
            timezone=env.get("DEFAULT_TIMEZONE", "Europe/Moscow"),
        ),
        telegram=TelegramSection(bot_token=token),
        ai=AiSection(
            provider=provider,
            openai_api_key=env.get("OPENAI_API_KEY", ""),
            openai_base_url=env.get("OPENAI_API_BASE", "https://api.openai.com/v1"),
            openai_model=env.get("OPENAI_MODEL", "gpt-4.1-mini"),
            confidence_auto=float(env.get("HIGH_CONFIDENCE_THRESHOLD", "0.85")),
            confidence_ask=float(env.get("LOW_CONFIDENCE_THRESHOLD", "0.50")),
        ),
        reminders=RemindersSection(),
        logging=LoggingSection(level=env.get("LOG_LEVEL", "INFO")),
    )

    dump_to_ini(cfg, CONFIG_PATH)
    print(f"[import] saved: {CONFIG_PATH}")

    unknown = sorted(k for k in env if k not in KNOWN)
    if unknown:
        print()
        print("[import] Skipped (v3 does not use):")
        for k in unknown:
            note = IGNORED_NOTES.get(k, "")
            print(f"    - {k}" + (f"   ({note})" if note else ""))

    print()
    print("[import] Done. Run: python -m app.main")
    return 0


if __name__ == "__main__":
    sys.exit(main())
