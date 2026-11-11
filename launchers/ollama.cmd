@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

set "OLLAMA_EXE=%AI_ROOT%\apps\ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" (
  echo Ollama is not installed.
  echo.
  echo Download ollama-windows-amd64.zip from:
  echo   https://github.com/ollama/ollama/releases/latest
  echo Unpack its contents into:
  echo   %AI_ROOT%\apps\ollama
  echo.
  echo Or run:
  echo   powershell -ExecutionPolicy Bypass -File "%AI_ROOT%\tools\download-tools.ps1" -What ollama
  echo.
  pause
  exit /b 1
)

echo Ollama models: %OLLAMA_MODELS%
echo API:           http://%OLLAMA_HOST%
echo.
echo In another window you can run:
echo   "%OLLAMA_EXE%" pull qwen3:4b
echo   "%OLLAMA_EXE%" pull bge-m3
echo.
echo Press Ctrl+C to stop.
echo.

"%OLLAMA_EXE%" serve
pause
