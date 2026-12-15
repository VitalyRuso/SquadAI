@echo off
setlocal
if /I "%~1"=="modelos" set "SQUADAI_LAUNCH_MODE=modelos"
call "%~dp0squadai.cmd"
