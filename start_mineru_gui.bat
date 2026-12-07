@echo off
setlocal
cd /d "%~dp0"

if exist ".venv-mineru\Scripts\python.exe" (
    ".venv-mineru\Scripts\python.exe" -c "import PySide6" >nul 2>&1
    if not errorlevel 1 (
        start "MinerU GUI" ".venv-mineru\Scripts\pythonw.exe" "%~dp0mineru_gui.py"
        exit /b 0
    )
)

where pythonw.exe >nul 2>&1
if errorlevel 1 (
    echo Python GUI runtime not found. See README.md for installation steps.
    pause
    exit /b 1
)

start "MinerU GUI" pythonw.exe "%~dp0mineru_gui.py"
