@echo off
rem Repair absolute paths after the drive letter or folder changes.
rem Called automatically by launchers\_env.cmd; safe to run at any time.
setlocal
set "AI_ROOT=%~dp0.."
for %%I in ("%AI_ROOT%") do set "AI_ROOT=%%~fI"
set "PY=%AI_ROOT%\runtime\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%AI_ROOT%\tools\fix-paths.py" %*
if "%~1"=="" pause
endlocal
