"""Tkinter-мастер первого запуска (SPEC §9.3).

Показывается при отсутствии `data/config.ini` или при клике «Настройки» в tray.
Пишет валидный Settings в `config.ini` через `app.config.dump_to_ini`.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from app.config import (
    AiSection,
    AppSection,
    LoggingSection,
    RemindersSection,
    Settings,
    TelegramSection,
    dump_to_ini,
    load_from_ini,
)
from app.paths import CONFIG_PATH, ensure_data_dirs


TIMEZONES = [
    "Europe/Moscow",
    "Europe/Kaliningrad",
    "Europe/Samara",
    "Asia/Yekaterinburg",
    "Asia/Omsk",
    "Asia/Krasnoyarsk",
    "Asia/Irkutsk",
    "Asia/Yakutsk",
    "Asia/Vladivostok",
    "Asia/Magadan",
    "Asia/Kamchatka",
    "Europe/Kyiv",
    "Europe/Minsk",
    "Asia/Almaty",
    "UTC",
]


def _load_existing() -> Settings | None:
    try:
        return load_from_ini()
    except Exception:
        return None


def run_first_run_wizard() -> Settings | None:
    """Открыть GUI и дождаться «Сохранить». Возвращает новые Settings или None."""
    ensure_data_dirs()
    existing = _load_existing()

    root = tk.Tk()
    root.title("Ассистент поручений — настройка")
    root.geometry("480x460")
    root.resizable(False, False)

    pad = {"padx": 12, "pady": 6}

    ttk.Label(root, text="Telegram Bot Token:").pack(anchor="w", **pad)
    bot_token_var = tk.StringVar(value=(existing.telegram.bot_token if existing else ""))
    ttk.Entry(root, textvariable=bot_token_var, width=60).pack(fill="x", padx=12)

    ttk.Label(root, text="Получить у @BotFather в Telegram.", foreground="#666").pack(anchor="w", padx=12)

    ttk.Separator(root, orient="horizontal").pack(fill="x", padx=12, pady=10)

    ttk.Label(root, text="AI-провайдер:").pack(anchor="w", **pad)
    provider_var = tk.StringVar(value=(existing.ai.provider if existing else "openai"))
    frame_prov = ttk.Frame(root)
    frame_prov.pack(anchor="w", padx=12)
    ttk.Radiobutton(frame_prov, text="OpenAI", variable=provider_var, value="openai").pack(side="left")
    ttk.Radiobutton(frame_prov, text="Заглушка (без AI)", variable=provider_var, value="stub").pack(side="left", padx=12)

    ttk.Label(root, text="OpenAI API Key:").pack(anchor="w", **pad)
    api_key_var = tk.StringVar(value=(existing.ai.openai_api_key if existing else ""))
    ttk.Entry(root, textvariable=api_key_var, width=60, show="*").pack(fill="x", padx=12)

    ttk.Label(root, text="Модель:").pack(anchor="w", **pad)
    model_var = tk.StringVar(value=(existing.ai.openai_model if existing else "gpt-4.1-mini"))
    ttk.Entry(root, textvariable=model_var, width=30).pack(anchor="w", padx=12)

    ttk.Separator(root, orient="horizontal").pack(fill="x", padx=12, pady=10)

    row = ttk.Frame(root)
    row.pack(fill="x", padx=12)
    ttk.Label(row, text="Timezone:").pack(side="left")
    tz_var = tk.StringVar(value=(existing.app.timezone if existing else "Europe/Moscow"))
    ttk.Combobox(row, textvariable=tz_var, values=TIMEZONES, width=22).pack(side="left", padx=8)

    ttk.Label(row, text="Язык:").pack(side="left", padx=(16, 0))
    lang_var = tk.StringVar(value=(existing.app.language if existing else "ru"))
    ttk.Combobox(row, textvariable=lang_var, values=["ru", "en"], width=6).pack(side="left", padx=4)

    status_var = tk.StringVar(value="")
    ttk.Label(root, textvariable=status_var, foreground="#A33").pack(pady=4)

    result: dict[str, Settings | None] = {"value": None}

    def _on_save() -> None:
        try:
            settings = Settings(
                app=AppSection(language=lang_var.get(), timezone=tz_var.get()),
                telegram=TelegramSection(bot_token=bot_token_var.get().strip()),
                ai=AiSection(
                    provider=provider_var.get(),  # type: ignore[arg-type]
                    openai_api_key=api_key_var.get().strip(),
                    openai_model=model_var.get().strip() or "gpt-4.1-mini",
                ),
                reminders=RemindersSection(),
                logging=LoggingSection(),
            )
        except Exception as exc:  # Pydantic ValidationError
            status_var.set(str(exc))
            return
        dump_to_ini(settings, CONFIG_PATH)
        result["value"] = settings
        root.destroy()

    def _on_cancel() -> None:
        if messagebox.askyesno("Ассистент поручений", "Закрыть без сохранения?"):
            root.destroy()

    btns = ttk.Frame(root)
    btns.pack(fill="x", padx=12, pady=14, side="bottom")
    ttk.Button(btns, text="Сохранить и запустить", command=_on_save).pack(side="right")
    ttk.Button(btns, text="Отмена", command=_on_cancel).pack(side="right", padx=6)

    root.mainloop()
    return result["value"]
