#!/bin/bash
# One-command startup for Coding Mentor Bot

set -e

echo "🚀 Starting Coding Mentor Bot..."

# Check if .env exists in backend
if [ ! -f backend/.env ]; then
    echo "📝 Creating backend/.env from example..."
    cp backend/.env.example backend/.env
    echo "⚠️  Please edit backend/.env and add your API keys!"
    echo "   Required: GEMINI_API_KEY"
    echo "   Optional: ANTHROPIC_API_KEY, OPENAI_API_KEY, YOUTUBE_API_KEY, CLERK keys"
    exit 1
fi

# Start Docker services
echo "🐳 Starting PostgreSQL and Redis..."
docker-compose up -d postgres redis

# Wait for services to be healthy
echo "⏳ Waiting for database..."
until docker-compose exec -T postgres pg_isready -U mentor -d coding_mentor > /dev/null 2>&1; do
    sleep 1
done

echo "⏳ Waiting for Redis..."
until docker-compose exec -T redis redis-cli ping > /dev/null 2>&1; do
    sleep 1
done

echo "✅ Database and Redis are ready!"

# Run migrations
echo "🔄 Running database migrations..."
docker-compose exec -T backend alembic upgrade head || true

# Start backend and frontend
echo "🎯 Starting backend and frontend..."
docker-compose up -d backend frontend

echo ""
echo "✨ Coding Mentor Bot is running!"
echo "   Frontend: http://localhost:5173"
echo "   Backend API: http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo ""
echo "📋 To view logs: docker-compose logs -f"
echo "🛑 To stop: docker-compose down"