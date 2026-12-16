@echo off
setlocal
for %%m in (modelos distribuir aportar) do if /I "%~1"=="%%m" set "SQUADAI_LAUNCH_MODE=%%m"
call "%~dp0squadai.cmd"
