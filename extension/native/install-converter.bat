@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-converter.ps1" %*
pause
