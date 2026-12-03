@echo off
rem Vega PowerPlay Editor - source launcher
rem Prefers a windowed interpreter so no console window is left open.
cd /d "%~dp0"

where pythonw >nul 2>&1
if not errorlevel 1 (
    start "" pythonw main.py %*
    exit /b 0
)

where pyw >nul 2>&1
if not errorlevel 1 (
    start "" pyw -3 main.py %*
    exit /b 0
)

echo [error] No suitable Python found (need 3.8+ with tkinter).
echo Install Python from python.org and enable "Add Python to PATH".
pause
exit /b 1
