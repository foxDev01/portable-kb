@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

set "COMFY=%AI_ROOT%\apps\comfyui\ComfyUI_windows_portable"
if not exist "%COMFY%\ComfyUI\main.py" (
  echo ComfyUI is not installed.
  echo Run: tools\download-tools.ps1 -What comfyui
  pause
  exit /b 1
)

cd /d "%COMFY%"

where nvidia-smi >nul 2>nul
if not errorlevel 1 (
  if exist "run_nvidia_gpu.bat" (
    echo Starting ComfyUI with NVIDIA GPU...
    call "run_nvidia_gpu.bat"
    goto done
  )
)

echo Starting ComfyUI on CPU...
call "run_cpu.bat"

:done
pause
