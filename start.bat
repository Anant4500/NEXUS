@echo off
rem Double-click to start NEXUS on this computer.
title NEXUS
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo   Python is not installed. Get it from https://www.python.org/downloads/
  echo   and tick "Add python.exe to PATH" while installing.
  echo.
  pause
  exit /b 1
)
"%PY%" scripts\start.py %*
if errorlevel 1 pause
