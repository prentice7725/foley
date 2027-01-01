@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run Setup-AI.cmd first.
 pause
 exit /b 1
)
.venv\Scripts\python.exe foley.py --map %*
if errorlevel 1 pause
