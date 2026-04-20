# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — собирает run.exe одним файлом.

Сборка:
    scripts\build.bat

Дата-файлы:
    alembic/           — миграции должны поехать в бандл
    alembic.ini        — его читает alembic_runner
    app/infrastructure/ai/prompts — промпты для AI
"""
from PyInstaller.utils.hooks import collect_submodules, collect_data_files


block_cipher = None


hidden_imports = (
    collect_submodules("aiogram")
    + collect_submodules("sqlalchemy.dialects.sqlite")
    + collect_submodules("alembic")
    + collect_submodules("apscheduler")
)


data_files = [
    ("alembic", "alembic"),
    ("alembic.ini", "."),
    ("app/infrastructure/ai/prompts", "app/infrastructure/ai/prompts"),
]


a = Analysis(
    ["app/main.py"],
    pathex=["."],
    binaries=[],
    datas=data_files,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["numpy", "pandas", "matplotlib", "scipy", "tkinter.test"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="run",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,   # без чёрного окна
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
