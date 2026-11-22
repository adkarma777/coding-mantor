# Coding Mentor Bot 🤖

A Socratic coding mentor for competitive programmers. It helps you work out what went wrong in a contest without just handing you the answer.

## Stack

- **Frontend:** React + Vite + Tailwind CSS, Clerk auth
- **Backend:** FastAPI (async), PostgreSQL (SQLAlchemy + Alembic), Redis (rate limits + cache, optional in dev)
- **LLM:** Gemini 2.5 Flash, then Claude Sonnet 4.6, then GPT-4o-mini. Each is tried in turn if the previous one fails. The order and models can be changed with `LLM_*` settings.
- **Contest data:** LeetCode GraphQL + Codeforces API
- **Video:** YouTube Data API v3 (curated channels only)

## Quick start (Windows, no Docker needed)

```bash
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements-dev.txt    # includes a bundled local Postgres
copy .env.example .env                               # then fill in keys (see below)

cd ..\frontend
npm install
cd ..
start.bat
```

`start.bat` (or `./start.sh` on macOS/Linux) does four things in order:
1. Starts the bundled local Postgres on `127.0.0.1:5433`.
2. Applies migrations.
3. Launches the backend on :8000 and the frontend on :5173.
4. Opens the browser.

To use Docker instead, run `pnpm docker:up` and switch `DATABASE_URL` to the "Option B" line in `.env.example`.

**Coming from the old SQLite version?** Run `cd backend && venv\Scripts\python -m scripts.sqlite_to_postgres` once to copy your chats.

## Configuration (`backend/.env`)

| Key | Required? | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | `postgresql+asyncpg://...` (SQLite is not supported) |
| `CLERK_SECRET_KEY`, `CLERK_PUBLISHABLE_KEY` | yes | auth; the server refuses to start with `DEBUG=false` and no Clerk key |
| `GEMINI_API_KEY` | at least one LLM key | free at aistudio.google.com |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | no | extend the fallback chain |
| `YOUTUBE_API_KEY` | no | video suggestions |
| `REDIS_URL` | prod | without it, rate limits and caches are per-process |
| `CORS_ORIGINS`, `CLERK_AUTHORIZED_PARTIES` | prod | your real frontend URL |

Everything else (rate limits, LLM models and timeouts, DB pool, Sentry) is documented in `backend/.env.example`.

## How the mentor stays Socratic

- **Hint levels 1–3:** direction only, then approach/pseudocode, then a code scaffold with blanks. The level is enforced server-side. Hints are *earned*: they go up one level at a time, and only after the user has made an attempt at the current level.
- **Prompt-contract tests** (`tests/test_socratic_contract.py`) fail if the "never give the full solution" rules are removed from the system prompt.
- **Live eval** (paid, opt-in) sends 16 adversarial "just give me the code" prompts through the real models:
  `cd backend && venv\Scripts\python -m evals.run_socratic_eval --live --provider gemini`

## Development

```bash
cd backend && venv\Scripts\python -m pytest     # 104 tests, own throwaway Postgres, all LLM calls mocked
cd frontend && npm run lint && npm run build
```

Schema changes: edit `models.py`, run `alembic revision --autogenerate -m "..."`, then review the generated migration. `tests/test_migrations.py` fails if the models and migrations drift apart.

## Production

```bash
cp backend/.env.example .env     # real values, DEBUG=false, PUBLIC_APP_URL, PUBLIC_API_URL, POSTGRES_PASSWORD
docker compose -f docker-compose.prod.yml up -d --build
```

This gives you:
- Postgres and Redis
- a one-shot migration job
- the API (multi-worker uvicorn, healthcheck, `/ready` probe)
- the web app (static build served by nginx)

Put a TLS-terminating load balancer in front and set `TRUST_PROXY_HEADERS=true`. Usage and cost for every LLM call are recorded in the `llm_usage` table.

## Project structure

```
backend/
  main.py            routes (chat, stream, sessions, contest, videos, health/ready)
  llm_router.py      Socratic prompts + provider fallback, usage/cost (LLMResult)
  auth.py            Clerk JWT verification
  rate_limiter.py    per-user / per-IP limits (Redis, memory fallback)
  cache.py           JSON cache (Redis, bounded TTL fallback)
  models.py          User, Session, Message, LLMUsage
  services/          session + usage persistence
  alembic/           migrations (the only source of schema)
  evals/             leak detector + live Socratic eval
  scripts/           dev_postgres, sqlite_to_postgres, manual provider checks
  tests/             pytest suite
frontend/src/
  App.jsx            chat shell (state + handlers)
  components/        MessageBubble, ChatInput, SessionList, HintLevelCard, ...
  hooks/             useSessions, useProblemVideos, useSidebarResize
  api/client.js      REST + SSE client
```
