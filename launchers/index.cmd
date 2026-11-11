@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

echo Indexing documents from: %AI_ROOT%\data
"%PY%" "%AI_ROOT%\kb.py" index %*

echo.
pause
