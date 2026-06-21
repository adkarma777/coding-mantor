#!/bin/bash
# Development startup (without Docker)

set -e

echo "🚀 Starting Coding Mentor Bot (dev mode)..."

# Check if .env exists in backend
if [ ! -f backend/.env ]; then
    echo "📝 Creating backend/.env from example..."
    cp backend/.env.example backend/.env
    echo "⚠️  Please edit backend/.env and add your API keys!"
    echo "   Required: GEMINI_API_KEY"
    echo "   Optional: ANTHROPIC_API_KEY, OPENAI_API_KEY, YOUTUBE_API_KEY, CLERK keys"
    exit 1
fi

# Start PostgreSQL and Redis via Docker
echo "🐳 Starting PostgreSQL and Redis..."
sudo docker-compose up -d postgres redis

# Wait for services to be healthy
echo "⏳ Waiting for database..."
until sudo docker-compose exec -T postgres pg_isready -U mentor -d coding_mentor > /dev/null 2>&1; do
    sleep 1
done

echo "⏳ Waiting for Redis..."
until sudo docker-compose exec -T redis redis-cli ping > /dev/null 2>&1; do
    sleep 1
done

echo "✅ Database and Redis are ready!"

# Run migrations
echo "🔄 Running database migrations..."
cd backend && /home/anshul/Documents/coding-mentor-bot/backend/venv/bin/alembic upgrade head

# Start backend in background
echo "🎯 Starting backend..."
cd /home/anshul/Documents/coding-mentor-bot/backend && /home/anshul/Documents/coding-mentor-bot/backend/venv/bin/uvicorn main:app --reload --port 8000 &
BACKEND_PID=$!

# Start frontend
echo "🎨 Starting frontend..."
cd /home/anshul/Documents/coding-mentor-bot/frontend && npm run dev &
FRONTEND_PID=$!

# Trap cleanup
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; sudo docker-compose down; exit" INT TERM

echo ""
echo "✨ Coding Mentor Bot is running!"
echo "   Frontend: http://localhost:5173"
echo "   Backend API: http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop..."

wait