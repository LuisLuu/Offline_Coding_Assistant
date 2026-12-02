@echo off
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0engine\launcher.ps1" -Action stop
echo Local Coding Office stopped. Ports 8081, 8000, 5173 and VRAM are free.
timeout /t 2 /nobreak >nul
