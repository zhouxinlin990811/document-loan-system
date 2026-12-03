@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
 set "PYTHON=python"
) else (
 set "PYTHON=py -3"
)
%PYTHON% -c "import sys; assert sys.version_info >= (3,12), 'Python 3.12 or newer is required'"
if errorlevel 1 goto failed
%PYTHON% -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe setup_local.py
if errorlevel 1 goto failed
echo Setup complete. Double-click start-local.cmd to run.
pause
exit /b 0
:failed
echo Setup failed. Read README.md and the message above.
pause
exit /b 1
