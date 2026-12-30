@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\cocfarm.exe" (
    echo [ERROR] .venv\Scripts\cocfarm.exe not found in %cd%.
    pause
    exit /b 1
)
set "USE_PS5=1"
start "" ".venv\Scripts\cocfarm.exe"
