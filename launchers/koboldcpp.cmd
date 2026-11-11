@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

rem Prefer the nocuda build: on old NVIDIA drivers the CUDA build fails with
rem "PTX was compiled with an unsupported toolchain", while nocuda selects
rem Vulkan automatically and still loads the model on the GPU.
set "KCPP="
if exist "%AI_ROOT%\apps\koboldcpp\koboldcpp-nocuda.exe" set "KCPP=%AI_ROOT%\apps\koboldcpp\koboldcpp-nocuda.exe"
if not defined KCPP if exist "%AI_ROOT%\apps\koboldcpp\koboldcpp.exe" set "KCPP=%AI_ROOT%\apps\koboldcpp\koboldcpp.exe"

if not defined KCPP (
  echo KoboldCpp is not installed.
  echo Download it from https://github.com/LostRuins/koboldcpp/releases/latest
  echo and put the exe into: %AI_ROOT%\apps\koboldcpp
  echo.
  echo Or run:
  echo   powershell -ExecutionPolicy Bypass -File "%AI_ROOT%\tools\download-tools.ps1" -What koboldcpp-nocuda
  echo.
  pause
  exit /b 1
)

rem Pick a model by profile: low profiles prefer 1.5b/1.7b, bigger ones 4b.
set "MODEL="
if /i "%AI_PROFILE%"=="low" (
  for %%F in ("%AI_ROOT%\models\llm\*1.5b*.gguf" "%AI_ROOT%\models\llm\*1.7b*.gguf" "%AI_ROOT%\models\llm\*0.5b*.gguf") do (
    if not defined MODEL if exist "%%~fF" set "MODEL=%%~fF"
  )
)
if /i "%AI_PROFILE%"=="medium" (
  for %%F in ("%AI_ROOT%\models\llm\*4b*.gguf" "%AI_ROOT%\models\llm\*3b*.gguf") do (
    if not defined MODEL if exist "%%~fF" set "MODEL=%%~fF"
  )
)
if /i "%AI_PROFILE%"=="high" (
  for %%F in ("%AI_ROOT%\models\llm\*8b*.gguf" "%AI_ROOT%\models\llm\*4b*.gguf") do (
    if not defined MODEL if exist "%%~fF" set "MODEL=%%~fF"
  )
)
rem Fallbacks: explicit override, then any gguf on disk.
if not defined MODEL set "MODEL=%AI_MODEL%"
if not defined MODEL (
  for %%F in ("%AI_ROOT%\models\llm\*.gguf") do (
    if not defined MODEL if exist "%%~fF" set "MODEL=%%~fF"
  )
)

if not defined MODEL (
  echo No .gguf model found in %AI_ROOT%\models\llm
  echo Download one, for example: launchers\pull.cmd %AI_RECOMMENDED%
  pause
  exit /b 1
)

set "EXTRA_FLAGS="
echo %KCPP% | findstr /i "nocuda" >nul
if errorlevel 1 (
  where nvidia-smi >nul 2>nul
  if not errorlevel 1 set "EXTRA_FLAGS=--usecublas"
)
if "%AI_LOWVRAM%"=="1" set "EXTRA_FLAGS=%EXTRA_FLAGS% --lowvram"

set "THREAD_ARGS="
if not "%AI_THREADS%"=="0" set "THREAD_ARGS=--threads %AI_THREADS%"

echo Profile: %AI_PROFILE%   (ctx %AI_CTX%, RAM %AI_RAM_GB% GB)
echo Model:   %MODEL%
echo URL:     http://127.0.0.1:5001
echo.
echo Press Ctrl+C to stop.
echo.

"%KCPP%" --model "%MODEL%" --contextsize %AI_CTX% --port 5001 %EXTRA_FLAGS% %THREAD_ARGS% %*
pause
