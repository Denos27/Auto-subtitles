@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [Auto-Subtitles] Creating virtual environment...
    python -m venv .venv || goto :err
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :err
)

".venv\Scripts\python.exe" main.py
exit /b 0

:err
echo.
echo [Auto-Subtitles] Installation failed. Check Python (python --version^)
pause
exit /b 1
