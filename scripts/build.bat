@echo off
REM ==========================================================================
REM  ForSmarty v3 — сборка одного EXE для Windows.
REM  Запускать из корня репозитория.
REM ==========================================================================

setlocal enabledelayedexpansion

where python >nul 2>nul
if errorlevel 1 (
    echo [build] Python не найден в PATH.
    exit /b 1
)

if not exist ".venv" (
    echo [build] Создаю виртуальное окружение .venv ...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [build] Обновляю pip ...
python -m pip install --upgrade pip >nul

echo [build] Устанавливаю зависимости ...
pip install -e .[build] || exit /b 1

echo [build] Чищу старые артефакты ...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [build] PyInstaller ...
pyinstaller run.spec --clean --noconfirm || exit /b 1

echo.
echo [build] Готово: dist\run.exe
dir /B dist
endlocal
