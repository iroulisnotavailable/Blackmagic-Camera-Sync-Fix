@echo off
setlocal
where python.exe >nul 2>&1
if errorlevel 1 (
    echo Python 3.10+ is required. See README.md for setup.
    pause
    exit /b 1
)
python.exe -I -X utf8 "%~dp0sync_mov.py"
set "result=%errorlevel%"
pause
exit /b %result%
