@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-d2rprice\Scripts\pythonw.exe"
if not exist "%PY%" (
  echo Missing desktop environment:
  echo   "%PY%"
  pause
  exit /b 1
)
start "" "%PY%" launcher.pyw

