@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0ops\tunnel.ps1"
if errorlevel 1 exit /b 1
powershell.exe -NoProfile -Command "for($i=0;$i -lt 20;$i++){try{$wc=New-Object Net.WebClient;$wc.Proxy=$null;$null=$wc.DownloadString('http://127.0.0.1:18080/api/health'); Start-Process 'http://127.0.0.1:18080/';exit 0}catch{Start-Sleep -Seconds 1}};Write-Error 'Check Tailscale and SSH';exit 1"
if errorlevel 1 pause
