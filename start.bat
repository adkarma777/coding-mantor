@echo off
echo ===================================================
echo   Starting Coding Mentor Bot (Windows Dev Mode)
echo ===================================================

cd /d "%~dp0"

if not exist "backend\.env" (
    echo [INFO] Copying backend\.env.example to backend\.env...
    copy backend\.env.example backend\.env
)

if not exist "frontend\.env" (
    echo [INFO] Creating frontend\.env...
    echo VITE_API_URL=http://localhost:8000> frontend\.env
    echo VITE_CLERK_PUBLISHABLE_KEY=pk_test_ZW5kbGVzcy1hbmVtb25lLTE4LmNsZXJrLmFjY291bnRzLmRldiQ>> frontend\.env
)

echo [1/2] Launching Backend Server on http://localhost:8000 ...
start "Coding Mentor - Backend" cmd /k "cd /d "%~dp0backend" && venv\Scripts\python.exe -m scripts.dev_postgres start && venv\Scripts\python.exe -m alembic upgrade head && venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000 --host 127.0.0.1"

echo [2/2] Launching Frontend Server on http://localhost:5173 ...
start "Coding Mentor - Frontend" cmd /k "cd /d "%~dp0frontend" && npm.cmd run dev -- --host 127.0.0.1 --port 5173"

timeout /t 3 >nul
start http://localhost:5173

echo.
echo Coding Mentor Bot is running!
echo - Frontend:    http://localhost:5173
echo - Backend API: http://localhost:8000
echo - Swagger Docs: http://localhost:8000/docs
echo ===================================================
