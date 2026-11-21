#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

if [ -d "$DIR/coding-mantor-main" ]; then
    BASE_DIR="$DIR/coding-mantor-main"
else
    BASE_DIR="$DIR"
fi

cd "$BASE_DIR"

if [ ! -f "backend/.env" ]; then
    cp backend/.env.example backend/.env 2>/dev/null || true
fi

if [ ! -f "frontend/.env" ]; then
    echo "VITE_API_URL=http://localhost:8000" > frontend/.env
    echo "VITE_CLERK_PUBLISHABLE_KEY=pk_test_ZW5kbGVzcy1hbmVtb25lLTE4LmNsZXJrLmFjY291bnRzLmRldiQ" >> frontend/.env
fi

echo "==================================================="
echo "🚀 Starting Coding Mentor Bot..."
echo " - Frontend:    http://localhost:5173"
echo " - Backend API: http://localhost:8000"
echo " - Swagger UI:  http://localhost:8000/docs"
echo "==================================================="

# Start backend
cd "$BASE_DIR/backend"
if [ -f "venv/Scripts/python.exe" ]; then
    PYTHON_CMD="./venv/Scripts/python.exe"
elif [ -f "venv/bin/python" ]; then
    PYTHON_CMD="./venv/bin/python"
else
    PYTHON_CMD="python"
fi

"$PYTHON_CMD" -m scripts.dev_postgres start || exit 1
"$PYTHON_CMD" -m alembic upgrade head || { echo "[ERROR] Migrations failed - is PostgreSQL running and DATABASE_URL correct in backend/.env?"; exit 1; }
"$PYTHON_CMD" -m uvicorn main:app --reload --port 8000 --host 127.0.0.1 &
BACKEND_PID=$!

# Start frontend
cd "$BASE_DIR/frontend"
if command -v npm.cmd &> /dev/null; then
    NPM_CMD="npm.cmd"
else
    NPM_CMD="npm"
fi

"$NPM_CMD" run dev -- --host 127.0.0.1 --port 5173 &
FRONTEND_PID=$!

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM EXIT

(sleep 3 && (cmd.exe /c start http://localhost:5173 2>/dev/null || start http://localhost:5173 2>/dev/null)) &

wait