@echo off
rem Double-click to start the voice agent. The first run sets everything up (about two minutes).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Setting up for the first time...
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
)
if not exist .venv\Scripts\python.exe (
  echo Python 3.11 or newer is needed. Get it from https://www.python.org/downloads and tick "Add to PATH".
  pause & exit /b 1
)
.venv\Scripts\python -c "import fastmcp, fastapi, uvicorn, dotenv" 2>nul || .venv\Scripts\python -m pip install -q -e ".[dev]"
if errorlevel 1 (echo Setup failed. Check your internet connection and try again. & pause & exit /b 1)
if not exist .env copy .env.example .env >nul
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8000"
.venv\Scripts\python -m agent.server
pause
