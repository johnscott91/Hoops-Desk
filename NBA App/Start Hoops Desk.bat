@echo off
rem Double-click to start Hoops Desk on this PC and on phones on the same Wi-Fi.
rem Close this window to stop it.
cd /d "%~dp0"
python server.py --lan
pause
