@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-d2rprice\Scripts\python.exe"
if exist "%PY%" (
    "%PY%" -B quality_check.py
) else (
    python -B quality_check.py
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
