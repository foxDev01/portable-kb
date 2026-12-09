@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

set "KCPP="
if exist "%AI_ROOT%\apps\koboldcpp\koboldcpp-nocuda.exe" set "KCPP=%AI_ROOT%\apps\koboldcpp\koboldcpp-nocuda.exe"
if not defined KCPP if exist "%AI_ROOT%\apps\koboldcpp\koboldcpp.exe" set "KCPP=%AI_ROOT%\apps\koboldcpp\koboldcpp.exe"

if not defined KCPP (
  echo KoboldCpp is not installed. Put it into: %AI_ROOT%\apps\koboldcpp
  pause
  exit /b 1
)

set "MODEL=%AI_ROOT%\models\llm\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q6_K_P.gguf"
set "MMPROJ=%AI_ROOT%\models\llm\mmproj-Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-f16.gguf"

if not exist "%MODEL%" (
  echo Model not found: %MODEL%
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
echo MMProj:  %MMPROJ%
echo URL:     http://127.0.0.1:5001
echo NOTE: Q6_K_P 35B-A3B is heavy for 8GB VRAM; best on a more powerful PC.
echo.
echo Press Ctrl+C to stop.
echo.

"%KCPP%" --model "%MODEL%" --mmproj "%MMPROJ%" --contextsize %AI_CTX% --port 5001 %EXTRA_FLAGS% %THREAD_ARGS% %*
pause
