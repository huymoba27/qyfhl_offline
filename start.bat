@echo off
cd /d "%~dp0"
echo Starting QYFHL Offline Server (WS :18888 / Web GM :18889)...
start "" http://127.0.0.1:18889
python server.py
pause
