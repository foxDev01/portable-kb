@echo off
rem Stop all AI services so the SSD can be unplugged safely.
echo Stopping AI services on E:\AI_SSD ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort 8081,11434,5001,8188 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"
taskkill /F /IM ollama.exe >nul 2>&1
taskkill /F /IM koboldcpp-nocuda.exe >nul 2>&1
taskkill /F /IM koboldcpp.exe >nul 2>&1
taskkill /F /IM open-webui.exe >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "$busy=@(Get-NetTCPConnection -LocalPort 8081,11434,5001,8188 -State Listen -ErrorAction SilentlyContinue); if($busy.Count -eq 0){ Write-Output 'All ports free (8081, 11434, 5001, 8188).' } else { Write-Output ('STILL BUSY: ' + (($busy | Select-Object -ExpandProperty LocalPort -Unique) -join ', ')) }"
echo Done. Close console windows and eject the drive when its LED stops blinking.
echo To work again later: launchers\ollama.cmd, launchers\webui.cmd, launchers\koboldcpp.cmd
pause