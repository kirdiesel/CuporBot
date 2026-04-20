"""Canonical filesystem paths used by the app.

Rule: everything the user "sees" lives next to the EXE in a `data/` folder.
When the app is launched from source (for development) — `data/` is created
next to the project root. When packaged with PyInstaller — `data/` is created
next to `run.exe`.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _executable_dir() -> Path:
    """Return directory of the running executable.

    For PyInstaller --onefile, `sys.argv[0]` points to the original EXE.
    For source runs, we use the current working directory's parent detection
    based on `pyproject.toml`.
    """
    # PyInstaller bundles set `sys.frozen`.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # Source run: start from this file's location and walk up to pyproject.
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


PROJECT_ROOT: Path = _executable_dir()
DATA_DIR: Path = Path(os.environ.get("FORSMARTY_DATA_DIR") or (PROJECT_ROOT / "data"))

CONFIG_PATH: Path = DATA_DIR / "config.ini"
DB_PATH: Path = DATA_DIR / "bot.db"
SCHEDULER_DB_PATH: Path = DATA_DIR / "apscheduler.db"
LOG_DIR: Path = DATA_DIR / "logs"
LOG_FILE: Path = LOG_DIR / "bot.log"
BACKUPS_DIR: Path = DATA_DIR / "backups"


def ensure_data_dirs() -> None:
    """Create data/ and its subfolders on first run."""
    for folder in (DATA_DIR, LOG_DIR, BACKUPS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
