@echo off
setlocal
chcp 65001 >nul
ssh.exe -T -o BatchMode=yes -o ConnectTimeout=6 dot-host "python3 -B -X utf8 ~/.local/share/echo-dotdot/status.py"
set "result=%errorlevel%"
if %result%==255 echo Cannot reach dot-host over SSH.
if /I not "%~1"=="--no-pause" pause
exit /b %result%
