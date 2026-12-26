@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Please run 1-install.bat first & pause & exit /b 1)
.venv\Scripts\python update.py
.venv\Scripts\python bot.py
if errorlevel 1 pause
