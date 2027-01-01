@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe foley.py --ai %*
if not errorlevel 1 exit /b 0
:failed
echo Please check the error above and your Python installation.
pause
exit /b 1
