@echo off
echo ============================================================
echo   Starting Stock Option Picker & Ngrok Tunnel
echo ============================================================

REM yfinance-based backend no longer requires OpenD checker

echo 1. Launching FastAPI Server...
start "Stock Picker Backend" cmd /k python server.py

echo 2. Waiting for backend to initialize...
timeout /t 3 >nul

echo 3. Launching Ngrok Tunnel...
start "Ngrok Tunnel" cmd /k ngrok http 8000

echo.
echo ============================================================
echo   System running!
echo   - Local: http://localhost:8000
echo   - Remote: Copy the HTTPS URL from the Ngrok command window.
echo ============================================================
timeout /t 5 >nul
