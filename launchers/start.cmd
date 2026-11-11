@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

rem One-click start: Ollama + Open WebUI, then opens the browser.
rem Safe to double-click anytime: already running components are skipped.

set "OLLAMA_PORT=11434"
set "WEBUI_PORT=8081"

powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort %OLLAMA_PORT% -State Listen -ErrorAction SilentlyContinue){ exit 1 }"
if %errorlevel% EQU 0 (
  echo [1/3] Starting Ollama...
  start "AI-SSD Ollama" /MIN cmd /c call "%~dp0ollama.cmd"
  :wait_ollama
  timeout /t 2 /nobreak >nul
  powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort %OLLAMA_PORT% -State Listen -ErrorAction SilentlyContinue){ exit 0 } else { exit 1 }"
  if errorlevel 1 goto wait_ollama
) else (
  echo [1/3] Ollama already running - skip.
)
echo [1/3] Ollama is up.

powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort %WEBUI_PORT% -State Listen -ErrorAction SilentlyContinue){ exit 1 }"
if %errorlevel% EQU 0 (
  echo [2/3] Starting Open WebUI...
  start "AI-SSD WebUI" /MIN cmd /c call "%~dp0webui.cmd"
  :wait_webui
  timeout /t 2 /nobreak >nul
  powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort %WEBUI_PORT% -State Listen -ErrorAction SilentlyContinue){ exit 0 } else { exit 1 }"
  if errorlevel 1 goto wait_webui
) else (
  echo [2/3] Open WebUI already running - skip.
)
echo [2/3] Open WebUI is up.

echo [3/3] Opening browser...
start "" "http://127.0.0.1:8081/"

echo.
echo Chat:        http://127.0.0.1:8081
echo Models:      qwen2.5-coder:7b (code), qwen3:4b (chat), "Qwen Coder + Docs" (RAG)
echo Stop:        launchers\stop-all.cmd
echo Unplug disk: tools\offline-eject.cmd
echo.
pause
