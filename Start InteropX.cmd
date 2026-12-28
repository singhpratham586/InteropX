@echo off
setlocal
cd /d "%~dp0"
title InteropX - Local workspace
where python.exe >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.11 or newer and enable Python on PATH.
  pause
  exit /b 1
)
python -B run.py --open
if errorlevel 1 (
  echo.
  echo If the default port is in use, try python run.py --open --port 8770
  pause
  exit /b 1
)
endlocal
