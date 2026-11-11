@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

"%PY%" "%AI_ROOT%\kb.py" list %*

echo.
pause
