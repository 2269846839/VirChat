@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set VIRCHAT_OPEN=1
if not exist ".venv\Scripts\python.exe" (
  uv sync --frozen --python 3.12 || goto fail
)
if not exist "dist\index.html" (
  call npm.cmd ci --no-audit --no-fund || goto fail
  call npm.cmd run build || goto fail
)
ollama list >nul 2>&1
if errorlevel 1 echo Ollama is not ready. Start it to generate replies.
".venv\Scripts\python.exe" server.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Please check the messages above. If VirChat is open, visit http://127.0.0.1:8080
pause
exit /b 1
