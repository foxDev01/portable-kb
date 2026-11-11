@echo off
rem Double-click wrapper for check-health.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-health.ps1" %*
echo.
pause
