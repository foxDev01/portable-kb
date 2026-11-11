@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

if not exist "%AI_ROOT%\venv\Scripts\open-webui.exe" (
  echo Open WebUI is not installed.
  echo Run launchers\setup-webui.cmd first.
  pause
  exit /b 1
)

rem Keep everything Open WebUI writes on this drive.
cd /d "%AI_ROOT%"

set "WEBUI_AUTH=false"
set "WEBUI_NAME=Local KB"
set "DATA_DIR=%AI_ROOT%\index\webui"
set "HF_HOME=%AI_ROOT%\models\hf"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"
set "WEBUI_SECRET_KEY=local-kb-portable-secret-key-2026"

echo Open WebUI: http://127.0.0.1:8081
echo Ollama:     http://127.0.0.1:11434
echo Data:       %DATA_DIR%
if "%AI_PROFILE%"=="low" (
  echo.
  echo [!] Weak-RAM profile detected: %AI_RAM_GB% GB. Open WebUI may be slow
  echo     on this machine. Consider launchers\koboldcpp.cmd instead.
)
echo.
echo Press Ctrl+C to stop.
echo.

"%AI_ROOT%\venv\Scripts\open-webui.exe" serve --host 127.0.0.1 --port 8081
pause
