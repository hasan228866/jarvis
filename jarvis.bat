@echo off
title JARVIS PC Receiver
cd /d "%~dp0"
echo Memeriksa komponen...
python -m pip install -q -r requirements.txt
echo.
python server.py
pause