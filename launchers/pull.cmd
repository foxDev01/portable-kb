@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

set "OLLAMA_EXE=%AI_ROOT%\apps\ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" (
  echo Ollama is not installed. Run tools\download-tools.ps1 -What ollama
  pause
  exit /b 1
)

if "%~1"=="" (
  echo Usage: pull.cmd MODEL
  echo.
  echo Recommended:
  echo   pull.cmd qwen3:1.7b    ~1.4 GB, weak PC
  echo   pull.cmd qwen3:4b      ~2.6 GB, 8 GB RAM
  echo   pull.cmd qwen3:8b      ~5.2 GB, 16 GB RAM
  echo   pull.cmd bge-m3        ~1.2 GB, embeddings for RAG
  echo.
  echo Keep launchers\ollama.cmd running in another window.
  pause
  exit /b 0
)

if /i "%~1"=="list" (
  "%OLLAMA_EXE%" list
  pause
  exit /b 0
)

"%OLLAMA_EXE%" pull %*
pause
