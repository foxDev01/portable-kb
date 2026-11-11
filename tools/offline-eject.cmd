@echo off
rem Quick offline-based safe removal for the external USB SSD (Realtek RTL9210).
rem Double-click this file; confirm UAC. It stops AI services, offlines the disk,
rem then the cable can be pulled safely.

rem --- self elevate ---
net session >nul 2>&1
if %errorlevel% NEQ 0 (
  echo Requesting administrator rights...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo [1/3] Stopping AI services...
call "%~dp0..\launchers\stop-all.cmd" < nul

echo [2/3] Offlining the disk (flushes caches, removes volume locks)...
set "SCRIPT_DRIVE=%~d0"
set "SCRIPT_DRIVE=%SCRIPT_DRIVE:~0,1%"
for /f %%N in ('powershell -NoProfile -Command "(Get-Partition -DriveLetter \"%SCRIPT_DRIVE%\").DiskNumber"') do set "DISKN=%%N"
if not defined DISKN (
  echo Cannot find disk number for %~dE
  pause
  exit /b 1
)
echo Disk number: %DISKN%
powershell -NoProfile -Command "Set-Disk -Number %DISKN% -IsOffline $true"
if %errorlevel% NEQ 0 (
  echo Offline failed - some file may still be open. Run again after closing editors windows.
  pause
  exit /b 1
)

echo [3/3] Disk is OFFLINE. You can pull the USB cable now.
echo.
echo NEXT TIME you plug it in: Win+X - Disk Management - right click the
echo offline disk - "Online". Then run launchers\ollama.cmd and launchers\webui.cmd.
echo.
pause