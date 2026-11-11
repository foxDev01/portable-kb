@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

echo Starting basic-pitch UI...
"%PY%" "%AI_ROOT%\tools\basic_pitch_ui.py" %*
if errorlevel 1 (
  echo.
  echo UI exited with an error.
  pause
)
exit /b %ERRORLEVEL%
