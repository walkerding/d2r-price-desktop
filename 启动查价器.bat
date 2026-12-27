@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-d2rprice\Scripts\pythonw.exe"
if not exist "%PY%" (
  echo 缺少桌面运行环境：
  echo   "%PY%"
  pause
  exit /b 1
)
start "" "%PY%" launcher.pyw

