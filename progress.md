# Progress Log - Coding Mentor Bot

## Project Overview
A Socratic coding mentor for competitive programmers. Helps users debug contest problems without giving direct answers.

## Tech Stack
- **Frontend**: React + Vite + Tailwind CSS (port 5173)
- **Backend**: FastAPI (Python) (port 8000)
- **Database**: PostgreSQL + Redis (Docker)
- **LLM**: Claude Sonnet 4.6 → Gemini 2.5 Flash → GPT-4o-mini fallback
- **Auth**: Clerk
- **Contest Data**: LeetCode GraphQL + Codeforces API
- **Video**: YouTube Data API v3 (curated channels)

## Backend Structure (`/backend`)
| File | Purpose |
|------|---------|
| `main.py` | FastAPI routes: `/health`, `/api/contest/lookup`, `/api/chat`, `/api/chat/stream`, `/api/session/*` |
| `llm_router.py` | Socratic prompt + Sonnet/Gemini/GPT streaming with fallback |
| `contest.py` | Parse contest input, fetch LC/CF data, build context |
| `youtube_search.py` | Search curated channels for problem videos |
| `database.py` | SQLAlchemy async engine, Redis client, init_db |
| `models.py` | User & Session models (PostgreSQL + JSONB) |
| `schemas.py` | Pydantic request/response models |
| `services/session_service.py` | CRUD for sessions/users |
| `auth.py` | Clerk JWT verification |
| `config.py` | Pydantic settings from .env |
| `cache.py` | Redis caching for contest data (24hr TTL) |

## Frontend Structure (`/frontend/src`)
| File | Purpose |
|------|---------|
| `App.jsx` | Main chat UI with sidebar (contest lookup, problem selection) |
| `components/MessageBubble.jsx` | Render messages with markdown + syntax highlighting |
| `components/ContestCard.jsx` | Display contest problems with difficulty tags |
| `components/VideoCards.jsx` | Show curated YouTube video links |
| `api/client.js` | Axios + fetch for API calls (REST + SSE streaming) |
| `auth/AuthProvider.jsx` | Clerk React provider wrapper |

## Key Features Implemented
1. **Contest Lookup**: Parse "LC 435" / "CF 950" → fetch problems via GraphQL/REST
2. **Socratic Chat**: LLM guided by strict prompt (never gives code, asks questions)
3. **Session Persistence**: PostgreSQL stores messages + contest context per user
4. **Streaming Responses**: SSE for real-time token streaming
5. **Video Recommendations**: YouTube search filtered to curated CP channels
6. **Auth**: Clerk integration (sign in required)
7. **Docker Compose**: Postgres + Redis + Backend + Frontend

## Commands
```bash
# Local dev
pnpm run dev          # Both frontend + backend
pnpm run dev:backend  # Backend only (uvicorn)
pnpm run dev:frontend # Frontend only (vite)

# Docker
pnpm run docker:up    # Start all services
pnpm run docker:down  # Stop all services
```

## Environment Variables Needed (`.env`)
```
ANTHROPIC_API_KEY=    # Optional (primary LLM)
GEMINI_API_KEY=       # Required (secondary LLM)
OPENAI_API_KEY=       # Optional (fallback)
YOUTUBE_API_KEY=      # Optional (video search)
CLERK_PUBLISHABLE_KEY= # Required (auth)
CLERK_SECRET_KEY=      # Required (auth)
DATABASE_URL=          # Postgres
REDIS_URL=             # Redis
```