@echo off
echo ============================================================
echo   Stopping Stock Option Picker & Ngrok Tunnel
echo ============================================================

echo 1. Stopping Ngrok...
taskkill /f /im ngrok.exe 2>nul

echo 2. Stopping Backend Server...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /f /pid %%a 2>nul
)

echo.
echo ============================================================
echo   Stopped successfully!
echo ============================================================
timeout /t 3 >nul
