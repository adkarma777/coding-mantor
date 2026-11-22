# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Common dev workflow uses `dev.sh` (starts Postgres + Redis via Docker, runs migrations, then launches backend + frontend):

```bash
./dev.sh
```

Root `package.json` scripts (pnpm workspace):

- `pnpm dev` — run frontend + backend concurrently
- `pnpm dev:frontend` / `pnpm dev:backend`
- `pnpm docker:up` / `pnpm docker:down` / `pnpm docker:logs`
- `pnpm db:migrate` — `alembic upgrade head` in `backend/`
- `pnpm db:import-sqlite` — one-time copy of the old `backend/coding_mentor.db` into Postgres (`scripts/sqlite_to_postgres.py`)

Backend (FastAPI, async SQLAlchemy):

- `cd backend && ./venv/bin/uvicorn main:app --reload --port 8000`
- Create migration: `cd backend && alembic revision --autogenerate -m "msg"`
- Apply: `alembic upgrade head`

Frontend (Vite + React):

- `cd frontend && npm run dev` (port 5173)
- Lint: `npm run lint` (eslint config in `eslint.config.js`)

Tests (backend): `cd backend && venv\Scripts\python -m pytest` (needs `pip install -r requirements-dev.txt`). The suite boots its own throwaway Postgres via `pgserver`, applies the real Alembic migrations, fakes Clerk with a local RSA key, and mocks all LLM/YouTube calls — it never touches `.env` services or spends API credits. `tests/test_migrations.py` fails if models and migrations drift.

## Architecture

**Stack:** FastAPI backend + React/Vite frontend, PostgreSQL (async via `asyncpg`), Redis cache, Clerk auth. LLM is multi-provider with automatic fallback.

**Backend layout (`backend/`):**

- `main.py` — FastAPI app, all HTTP routes. Two chat endpoints: `/api/chat` (non-stream JSON) and `/api/chat/stream` (SSE `text/event-stream`). Session endpoints persist conversations.
- `llm_router.py` — Socratic prompts + provider fallback. Order and models come from settings (`LLM_PROVIDER_ORDER`, default `gemini,anthropic,openai`; `GEMINI_MODEL` / `ANTHROPIC_MODEL` / `OPENAI_MODEL`). Each provider is one async stream on a shared client with timeouts; `get_mentor_response` just collects the stream. **Fallback happens only before the first chunk** — a mid-stream failure ends the reply with `INTERRUPTED_NOTICE` (never restart on another provider: that duplicates text). Every call returns an `LLMResult` (tokens split by billing rate, latency, errors); `MODEL_PRICES` drives cost estimates. Claude calls use top-level `cache_control` (auto prompt caching). The Socratic system prompt is load-bearing for the product (mentor must never give full solutions).
- `contest.py` — Parses user input like `"LC 435"` or `"CF 950"`, then fetches via LeetCode GraphQL or Codeforces REST. `build_contest_context` produces the string injected into LLM context.
- `youtube_search.py` — Curated YouTube Data API v3 search for problem walkthroughs.
- `database.py` — Async SQLAlchemy engine + session factory; lazily-initialized Redis client. `Base` declarative class lives here.
- `models.py` — `User`, `Session`, `Message` ORM models. `Session` stores the rendered `contest_context`, raw `contest_data` and the `focused_problem` (changing it resets the hint level); contest input `"daily"` resolves to today's LeetCode problem; history lives in `messages`. **Always order messages by `Message.seq`** (BIGINT identity), never `created_at` — `now()` is per-transaction, so timestamps tie.
- `services/session_service.py` — All DB mutations for users/sessions. Routes should call these rather than touching the ORM directly.
- `services/usage_service.py` — `record_usage()` writes one `llm_usage` row per LLM call (chat or summary) with tokens + estimated cost; it never raises.
- `auth.py` — Clerk JWT validation; `get_current_user_id` is the FastAPI dependency used by all session-scoped routes. Strict whenever `CLERK_SECRET_KEY` is set; the shared `dev_guest_user` is only used when `DEBUG=true` **and** Clerk is unconfigured. App refuses to start with `DEBUG=false` and no Clerk key.
- `rate_limiter.py` — Redis fixed-window limits (memory fallback if Redis is down). Dependencies `chat_rate_limit` (LLM routes, per-user min + day), `api_rate_limit` (YouTube-backed routes), `public_rate_limit` (unauthenticated, per-IP). The first two return the user id, so use them *instead of* `get_current_user_id` on those routes. Limits are configured in `config.py` / `.env`.
- `cache.py` — Redis helpers for caching contest fetches.
- `config.py` — Pydantic `Settings` (reads `backend/.env`).
- `alembic/` — Migrations. `database_url` in `config.py` must be the async URL (`postgresql+asyncpg://...`); alembic env handles the sync/async split.

**Chat request flow:** both endpoints share `_prepare_chat` (resolve user → get/create `Session` with ownership check → optional contest refresh → hint escalation → store user message) → call `llm_router` → persist assistant reply + usage row. The stream endpoint commits before streaming and writes the reply with its own DB session. Conversation summaries run as a background task after the response, only once history is large enough to be used.

**Frontend (`frontend/src/`):** `App.jsx` is the chat shell, `api/client.js` wraps axios calls, components in `components/` (`MessageBubble`, `ContestCard`, `VideoCards`). Auth uses Clerk via `auth/`. Tailwind + shadcn-style components (see `components.json`).

## Key constraints

- The Socratic persona in `llm_router.py` is product-critical — the mentor asks questions and gives hints, never the full solution. Do not weaken this prompt when editing the router.
- PostgreSQL only: `database_url` must be `postgresql+asyncpg://` (the app refuses anything else). Never switch routes to sync SQLAlchemy sessions.
- Schema is owned by Alembic — there is no `create_all`. The app refuses to start unless the DB is at alembic head; every model change needs a migration, and `alembic check` should report no drift.
- All session-scoped routes go through `get_current_user_id` (Clerk). The user is auto-created on first hit via `get_or_create_user`.
- `GEMINI_API_KEY` is the only strictly required LLM key (per `dev.sh`); Anthropic and OpenAI are optional but extend the fallback chain.
