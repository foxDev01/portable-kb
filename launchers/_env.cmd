@echo off
rem Shared environment. Call it from other launchers: call "%~dp0_env.cmd"
rem Detects hardware each time (RAM, GPU) and sets a profile:
rem   low    = up to 10 GB RAM  -> small model, ctx 1024-2048, no WebUI advice
rem   medium = 10-24 GB RAM     -> qwen3:4b, ctx 4096
rem   high   = 24 GB RAM and up -> long ctx, 8b-class models
rem Override before launching:  set AI_PROFILE=low

set "AI_ROOT=%~dp0.."
for %%I in ("%AI_ROOT%") do set "AI_ROOT=%%~fI"

if exist "%AI_ROOT%\runtime\python\python.exe" (
  set "PY=%AI_ROOT%\runtime\python\python.exe"
) else (
  echo [!] Portable Python not found at %AI_ROOT%\runtime\python\python.exe
  echo     Falling back to system Python. Run tools\download-tools.ps1 -What python
  set "PY=python"
)

rem --- repair absolute paths after a drive letter / folder change ----------
if exist "%AI_ROOT%\venv\pyvenv.cfg" (
  findstr /L /C:"home = %AI_ROOT%\runtime\python" "%AI_ROOT%\venv\pyvenv.cfg" >nul 2>&1 || (
    echo [!] Path changed - repairing venv and WebUI paths...
    "%PY%" "%AI_ROOT%\tools\fix-paths.py"
  )
)

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPYCACHEPREFIX=%AI_ROOT%\index\pycache"

rem Everything the AI stack writes must stay on this drive.
set "OLLAMA_MODELS=%AI_ROOT%\models\llm"
set "OLLAMA_HOST=127.0.0.1:11434"
set "DATA_DIR=%AI_ROOT%\index\webui"
set "HF_HOME=%AI_ROOT%\models\hf"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"
set "TORCH_HOME=%AI_ROOT%\models\torch"

rem --- hardware profile ---------------------------------------------------
rem (AI_PROFILE may be preset as an override; sysinfo.py honors it)
set "AI_CTX="
set "AI_THREADS="
set "AI_LOWVRAM="
set "AI_RECOMMENDED="
set "AI_RAM_GB="
set "AI_PROFILE_FILE=%AI_ROOT%\index\profile.env"

if exist "%AI_ROOT%\tools\sysinfo.py" (
  "%PY%" "%AI_ROOT%\tools\sysinfo.py" --env 2>nul > "%AI_PROFILE_FILE%"
)

if exist "%AI_PROFILE_FILE%" (
  for /f "usebackq tokens=1,* delims==" %%A in ("%AI_PROFILE_FILE%") do set "%%A=%%B"
)

if not defined AI_PROFILE set "AI_PROFILE=medium"
if not defined AI_CTX set "AI_CTX=4096"
if not defined AI_THREADS set "AI_THREADS=0"
if not defined AI_LOWVRAM set "AI_LOWVRAM=0"

rem --- Ollama tuned for one user; parallel slots speed up embedding loads ----
set "OLLAMA_NUM_PARALLEL=3"
set "OLLAMA_MAX_LOADED_MODELS=3"
if "%AI_PROFILE%"=="low" (
  set "OLLAMA_NUM_PARALLEL=1"
  set "OLLAMA_MAX_LOADED_MODELS=1"
)
set "OLLAMA_CONTEXT_LENGTH=%AI_CTX%"
if "%AI_PROFILE%"=="low" set "OLLAMA_KEEP_ALIVE=2m"

exit /b 0
