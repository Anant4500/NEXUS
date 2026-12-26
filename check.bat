@echo off
rem Double-click to check the whole of NEXUS. Takes two or three minutes.
title NEXUS check
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" scripts\check.py %*
pause