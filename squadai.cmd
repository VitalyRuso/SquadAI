@echo off
setlocal
cd /d "%~dp0" || exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0prototype\windows.ps1"
if errorlevel 1 (
  echo Puedes usar el chat en https://squadai-network.pages.dev/
  pause
  exit /b 1
)
