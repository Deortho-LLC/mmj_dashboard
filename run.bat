@echo off
cd /d "%~dp0"
call venv\Scripts\activate
start /min cmd /k "python mmj_dashboard.py"
timeout /t 2 /nobreak >nul
start chrome http://localhost:5050
