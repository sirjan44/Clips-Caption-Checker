@echo off
title Clips Caption Checker
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Clips Caption Checker is not set up on this computer yet.
  echo Follow "Set up on Windows" in README.md, then open this file again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
