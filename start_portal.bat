@echo off
title DevHunt
cd /d "%~dp0"

echo Starting server...
start /b "" .\venv\Scripts\python app.py

echo Waiting for server to be ready...
:waitloop
timeout /t 2 /nobreak >nul
powershell -Command "try { (Invoke-WebRequest -Uri http://127.0.0.1:8000/api/status -UseBasicParsing -TimeoutSec 2).StatusCode } catch { exit 1 }" >nul 2>&1
if errorlevel 1 goto waitloop

echo Server is ready! Opening browser...
start "" http://127.0.0.1:8000
start "" http://127.0.0.1:8000/all

echo.
echo ============================================
echo   Project Finder is running!
echo   Dashboard: http://127.0.0.1:8000
echo   Press Ctrl+C or close this window to stop
echo ============================================
echo.

pause >nul
