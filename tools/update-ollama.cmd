@echo off
chcp 65001 >nul
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI"

echo Updating portable Ollama...
powershell -ExecutionPolicy Bypass -File "%ROOT%\tools\update-ollama.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo [!] Update failed with code %RC%.
) else (
  echo [OK] Ollama update finished.
)
pause
exit /b %RC%