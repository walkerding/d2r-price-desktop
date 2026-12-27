@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-d2rprice\Scripts\python.exe"
if not exist "%PY%" (
  echo 缺少桌面运行环境：
  echo   "%PY%"
  pause
  exit /b 1
)
echo 正在启动 D2R 暗金物品查价器...
"%PY%" app.py
set EXITCODE=%errorlevel%
echo.
echo 程序已退出，退出代码：%EXITCODE%
if exist "%~dp0runtime\startup-error.log" (
  echo.
  type "%~dp0runtime\startup-error.log"
)
pause

