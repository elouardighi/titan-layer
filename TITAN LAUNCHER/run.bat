@echo off
title Titan Launcher
cd /d "%~dp0"

if exist "release\win-unpacked\Titan Launcher.exe" (
  start "" "release\win-unpacked\Titan Launcher.exe"
  exit /b 0
)

where npm >nul 2>nul
if errorlevel 1 (
  echo Node.js / npm was not found.
  echo Install Node.js 20+ or run the portable build in release\.
  pause
  exit /b 1
)

call npm start
