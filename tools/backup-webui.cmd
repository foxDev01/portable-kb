@echo off
setlocal enabledelayedexpansion
rem Back up Open WebUI data (knowledge vectors, chats, settings) to backup\.
rem Usage:  tools\backup-webui.cmd [--no-stop]
rem Best practice: let it stop services (default) so sqlite files are consistent.

set "AI_ROOT=%~dp0.."
for %%I in ("%AI_ROOT%") do set "AI_ROOT=%%~fI"

set "NOSTOP=0"
if /i "%~1"=="--no-stop" set "NOSTOP=1"

echo Backing up AI_SSD WebUI data...
if "%NOSTOP%"=="1" (
  echo [--no-stop] services are left running; tar may fail if webui.db is locked.
) else (
  call "%AI_ROOT%\launchers\stop-all.cmd" < nul
)

if not exist "%AI_ROOT%\backup" mkdir "%AI_ROOT%\backup"

for /f "tokens=1-3 delims=/.- " %%a in ("%date%") do set "DSTAMP=%%c%%b%%a"
set "TSTAMP=%time:~0,2%%time:~3,2%"
set "TSTAMP=%TSTAMP: =0%"
set "FNAME=webui-knowledge-%DSTAMP%-%TSTAMP%.tar.gz"

tar -czf "%AI_ROOT%\backup\%FNAME%" -C "%AI_ROOT%\index" webui

for %%F in ("%AI_ROOT%\backup\%FNAME%") do set "SIZE=%%~zF"
echo Backup created: backup\%FNAME%  (%SIZE% bytes)

echo.
echo Rotating old backups (keep last 3):
powershell -NoProfile -Command "$d='%AI_ROOT%\backup'; $f=Get-ChildItem $d -Filter 'webui-knowledge-*.tar.gz' | Sort-Object Name -Descending; $f | Select-Object -Skip 3 | Remove-Item -Force -ErrorAction SilentlyContinue"

echo.
echo Done. To restore: tools\restore-webui.cmd backup\%FNAME%
echo To work again now: launchers\start.cmd
echo.
pause