@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0ops\tunnel.ps1" -Stop
