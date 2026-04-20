"""Windows system-tray иконка (SPEC §9.4).

Запускается в отдельном потоке, чтобы не блокировать asyncio loop бота.
Меню минимальное: статус, открыть data/, открыть логи, выход.
"""
from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass

import pystray
from PIL import Image, ImageDraw, ImageFont

from app.paths import DATA_DIR, LOG_DIR


@dataclass(slots=True)
class TrayStatus:
    running: bool = False
    chats: int = 0
    active_tasks: int = 0
    last_activity: str = "—"


def _render_icon(color: str = "#4A90E2") -> Image.Image:
    """Сгенерировать иконку «F» на цветной плашке."""
    size = 64
    image = Image.new("RGBA", (size, size), color)
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    draw.text((18, 8), "F", fill="white", font=font)
    return image


def _open_in_explorer(path: os.PathLike[str] | str) -> None:
    """Открыть папку в Проводнике (Windows) / стандартном файл-менеджере."""
    path_str = os.fspath(path)
    try:
        if os.name == "nt":
            os.startfile(path_str)  # type: ignore[attr-defined]
        elif os.uname().sysname == "Darwin":  # type: ignore[attr-defined]
            subprocess.Popen(["open", path_str])
        else:
            subprocess.Popen(["xdg-open", path_str])
    except Exception:
        pass


class TrayApp:
    """Обёртка над pystray — живёт в отдельном потоке."""

    def __init__(self, on_quit: Callable[[], None]) -> None:
        self._on_quit = on_quit
        self._status = TrayStatus()
        self._icon = pystray.Icon(
            "ForSmarty",                 # internal name (не показывается)
            icon=_render_icon(),
            title="Ассистент поручений",  # tooltip
            menu=self._build_menu(),
        )
        self._thread: threading.Thread | None = None

    # ── публичный API ────────────────────────────────────────────────────
    def run(self) -> None:
        """Запустить иконку в отдельном потоке."""
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._icon.stop()

    def set_status(self, *, running: bool, chats: int = 0, active_tasks: int = 0, last_activity: str = "—") -> None:
        self._status = TrayStatus(
            running=running, chats=chats, active_tasks=active_tasks, last_activity=last_activity
        )
        self._icon.title = self._title()
        self._icon.icon = _render_icon("#4A90E2" if running else "#B33A3A")
        with suppress(Exception):
            self._icon.update_menu()

    # ── меню ─────────────────────────────────────────────────────────────
    def _title(self) -> str:
        s = self._status
        state = "Работает" if s.running else "Остановлен"
        return f"Ассистент поручений — {state} · чатов {s.chats} · активных задач {s.active_tasks}"

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(lambda _: self._title(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Открыть папку data/", lambda _: _open_in_explorer(DATA_DIR)),
            pystray.MenuItem("Открыть логи", lambda _: _open_in_explorer(LOG_DIR)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", self._quit_clicked),
        )

    def _quit_clicked(self, _icon, _item) -> None:
        self._on_quit()
