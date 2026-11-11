@echo off
setlocal enabledelayedexpansion
rem Restore Open WebUI data from a backup tar.gz made by backup-webui.cmd.
rem Usage:  tools\restore-webui.cmd backup\webui-knowledge-YYYYMMDD-HHMM.tar.gz

set "AI_ROOT=%~dp0.."
for %%I in ("%AI_ROOT%") do set "AI_ROOT=%%~fI"

if "%~1"=="" (
  echo Usage: %~n0 backup\webui-knowledge-YYYYMMDD-HHMM.tar.gz
  pause
  exit /b 1
)
set "ARC=%~f1"
if not exist "%ARC%" (
  echo Not found: %ARC%
  pause
  exit /b 1
)

call "%AI_ROOT%\launchers\stop-all.cmd" < nul

rem Keep the current state aside (nothing is deleted).
set "STAMP="
for /f %%D in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmm"') do set "STAMP=%%D"

if exist "%AI_ROOT%\index\webui" (
  echo Moving current webui state to index\webui-bak-%STAMP%...
  move "%AI_ROOT%\index\webui" "%AI_ROOT%\index\webui-bak-%STAMP%" >nul
)

echo Restoring from %ARC% ...
tar -xzf "%ARC%" -C "%AI_ROOT%\index"

rem After moving to another PC the user id may differ - rebind chats/knowledge.
if exist "%AI_ROOT%\runtime\python\python.exe" (
  "%AI_ROOT%\runtime\python\python.exe" "%AI_ROOT%\tools\webui_rebind_user.py"
)

echo.
echo Restored. Start WebUI: launchers\start.cmd
echo Previous state kept in index\webui-bak-%STAMP% (delete when satisfied).
echo.
pause