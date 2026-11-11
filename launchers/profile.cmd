@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

echo.
echo Hardware report:
echo.
"%PY%" "%AI_ROOT%\tools\sysinfo.py"
echo.
echo Current profile used by launchers: %AI_PROFILE%
echo To force another profile:
echo   set AI_PROFILE=low
echo   launchers\koboldcpp.cmd
echo.
pause
