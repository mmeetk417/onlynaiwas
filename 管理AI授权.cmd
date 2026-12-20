@echo off
setlocal
chcp 65001 >nul
pwsh.exe -NoProfile -File "%~dp0ops\access.ps1"
pause
