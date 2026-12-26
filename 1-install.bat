@echo off
cd /d "%~dp0"
py -3 -m venv .venv 2>nul || python -m venv .venv || (echo Please install Python 3 from python.org first & pause & exit /b 1)
.venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
echo Done. Now open 2-start.bat.
pause
