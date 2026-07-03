@echo off
taskkill /F /IM pythonw.exe >nul 2>&1
taskkill /F /IM cloudflared.exe >nul 2>&1
echo Bot stopped.
timeout /t 2 >nul