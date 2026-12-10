@echo off
setlocal
cd /d "%~dp0"
title TITAN LAYER
echo ============================================================
echo   TITAN LAYER  -  local Qwen3.5-35B-A3B inference
echo ============================================================
echo.
echo Starting gateway on http://127.0.0.1:1234
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10+ was not found in PATH.
  pause
  exit /b 1
)

python titan.py serve --open
pause
