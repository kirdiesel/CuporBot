@echo off
REM ==========================================================================
REM  ForSmarty v3 — dev-запуск через python (без сборки EXE).
REM ==========================================================================

setlocal

if not exist ".venv" (
    python -m venv .venv
)
call .venv\Scripts\activate.bat

pip install -e .[dev] >nul

REM data/ будет создана рядом
python -m app.main

endlocal
