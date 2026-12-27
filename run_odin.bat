@echo off
setlocal EnableExtensions
title ODIN - Local Launcher
set "ROOT=%~dp0"
cd /d "%ROOT%" || goto :failed

if not exist "backend\app\api.py" goto :wrong_folder
if not exist "backend\requirements.lock" goto :wrong_folder
if not exist "frontend\package.json" goto :wrong_folder

where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Install Node.js 24 and reopen this launcher.
    goto :failed
)

cd /d "%ROOT%backend" || goto :failed
if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul || goto :failed
        echo [SETUP] Created backend\.env.
        echo Add your GROQ_API_KEY and TAVILY_API_KEY, save, then run this file again.
        notepad ".env"
        pause
        exit /b 0
    )
    echo [ERROR] No backend\.env or .env.example found.
    goto :failed
)

if not exist ".venv\Scripts\python.exe" (
    where uv >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Install uv and Python 3.13 before first launch.
        echo Run: winget install --id astral-sh.uv -e
        goto :failed
    )
    echo [SETUP] Creating Windows Python 3.13 environment...
    uv venv --python 3.13 || goto :failed
)

.venv\Scripts\python.exe -c "import uvicorn, fastapi, langgraph, langchain_groq, sqlalchemy, dotenv, httpx" >nul 2>&1
if errorlevel 1 (
    where uv >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Install uv to install backend dependencies.
        goto :failed
    )
    echo [SETUP] Installing backend dependencies...
    uv pip install --python ".venv\Scripts\python.exe" -r requirements.lock || goto :failed
)

cd /d "%ROOT%frontend" || goto :failed
if not exist "node_modules\.bin\vite.cmd" (
    echo [SETUP] Installing frontend dependencies...
    call npm ci || goto :failed
)

echo [START] Launching FastAPI on port 8000...
start "ODIN Backend" /D "%ROOT%backend" cmd.exe /k ".venv\Scripts\python.exe -m uvicorn app.api:app --host 127.0.0.1 --port 8000"
echo [START] Launching Vite on port 5173...
start "ODIN Frontend" /D "%ROOT%frontend" cmd.exe /k "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"

echo [CHECK] Waiting for both local servers...
powershell -NoProfile -Command "$urls = @('http://127.0.0.1:8000/health','http://127.0.0.1:5173/'); for ($i=0; $i -lt 30; $i++) { try { foreach ($u in $urls) { $null = Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop }; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"
if errorlevel 1 (
    echo [WARNING] Servers did not both respond. Check their terminal windows.
    echo Backend: http://127.0.0.1:8000/docs
    echo Frontend: http://127.0.0.1:5173
    pause
    exit /b 1
)
start "" "http://127.0.0.1:5173/"
echo [READY] ODIN is running. Close both server windows to stop it.
exit /b 0

:wrong_folder
echo [ERROR] Place this BAT file in the ODIN root beside backend and frontend.
:failed
echo [ERROR] Launch stopped. Review the messages above.
pause
exit /b 1
