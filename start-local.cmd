@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Please create the Python virtual environment first. See README.md.
 pause
 exit /b 1
)
.venv\Scripts\python.exe launch_local.py
if errorlevel 1 (
 pause
 exit /b 1
)
