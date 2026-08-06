@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 还没装好环境，先看 README.md 的安装步骤。
  pause
  exit /b 1
)
echo 启动中，首次运行要下载模型，请耐心等。窗口别关，日志在这里看。
.venv\Scripts\python.exe main.py %*
if errorlevel 1 pause
