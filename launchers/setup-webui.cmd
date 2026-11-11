@echo off
chcp 65001 >nul
call "%~dp0_env.cmd"

if not exist "%AI_ROOT%\runtime\python\python.exe" (
  echo Portable Python not found. Run tools\download-tools.ps1 -What python
  pause
  exit /b 1
)

echo This will create a virtual environment and install Open WebUI.
echo Download size is roughly 1-3 GB. Continue? [y/N]
set /p "ANSWER="
if /i not "%ANSWER%"=="y" exit /b 0

if not exist "%AI_ROOT%\venv\Scripts\python.exe" (
  echo Creating venv...
  "%AI_ROOT%\runtime\python\python.exe" -m venv "%AI_ROOT%\venv"
  if errorlevel 1 goto failed
)

echo Upgrading pip...
"%AI_ROOT%\venv\Scripts\python.exe" -m pip install --upgrade pip --no-cache-dir
if errorlevel 1 goto failed

echo Installing Open WebUI...
"%AI_ROOT%\venv\Scripts\python.exe" -m pip install --no-cache-dir open-webui
if errorlevel 1 goto failed

echo.
echo Done. Start it with launchers\webui.cmd
pause
exit /b 0

:failed
echo.
echo Installation failed. Check your internet connection and free space.
pause
exit /b 1
