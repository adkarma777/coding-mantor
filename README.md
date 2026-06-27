# Coding Mentor Bot 🤖

A Socratic coding mentor for competitive programmers. Helps you figure out what went wrong in contests — without just giving you the answer.

## Stack

- **Frontend**: React + Vite + Tailwind CSS
- **Backend**: FastAPI (Python)
- **LLM**: Gemini 2.5 Flash → Claude Sonnet 4.6 → GPT-4o-mini fallback
- **Contest Data**: LeetCode GraphQL + Codeforces API
- **Video**: YouTube Data API v3 (curated channels only)

## Quick Start

### 1. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Add your API keys to .env
cp .env.example .env
# Edit .env: add GEMINI_API_KEY (required), ANTHROPIC_API_KEY (fallback), OPENAI_API_KEY (fallback), YOUTUBE_API_KEY (optional)
# You will also need CLERK_PUBLISHABLE_KEY and CLERK_SECRET_KEY for authentication.

uvicorn main:app --reload
# Runs on http://localhost:8000
```

### 2. Frontend

```bash
cd frontend
npm install
# Note: Ensure you add VITE_CLERK_PUBLISHABLE_KEY to frontend/.env.local
npm run dev
# Runs on http://localhost:5173
```

### 3. Alternative: One-command Start

If you have Docker installed, you can start PostgreSQL, Redis, the backend, and the frontend all at once:

```bash
./dev.sh
```

## API Keys needed

| Key                 | Where to get             | Required?           |
| ------------------- | ------------------------ | ------------------- |
| `GEMINI_API_KEY`    | aistudio.google.com      | Yes (primary LLM)   |
| `ANTHROPIC_API_KEY` | console.anthropic.com    | No (1st fallback)   |
| `OPENAI_API_KEY`    | platform.openai.com      | No (2nd fallback)   |
| `YOUTUBE_API_KEY`   | console.cloud.google.com | No (video search)   |
| `CLERK_PUBLISHABLE_KEY` | clerk.com            | Yes (auth)          |

## Usage

1. Open http://localhost:5173
2. Type a contest in the sidebar: `LC 435` or `CF 950`
3. Click a problem to focus on it
4. Chat with the mentor — it will guide you, not solve it for you

## Project Structure

```
coding-mentor-bot/
├── frontend/
│   └── src/
│       ├── App.jsx              # Main chat UI
│       ├── api/client.js        # Axios API calls
│       └── components/
│           ├── MessageBubble.jsx
│           ├── ContestCard.jsx
│           └── VideoCards.jsx
└── backend/
    ├── main.py                  # FastAPI routes
    ├── llm_router.py            # Gemini → Sonnet → GPT fallback
    ├── contest.py               # LC + CF data fetching
    ├── youtube_search.py        # Curated YT search
    └── config.py                # Settings / env vars
```

## Development Phases

- [x] **Phase 1: Project Scaffold & Infra** (FastAPI, React + Tailwind, PostgreSQL, Redis, Clerk)
- [x] **Phase 2: Contest Data Pipeline** (LeetCode GraphQL, Codeforces API, Redis caching)
- [x] **Phase 3: Multi-model LLM Engine** (Claude/Gemini/GPT-4o routing, Socratic persona, YouTube API)
- [x] **Phase 4: Chat UI & Socratic UX** (Streaming responses, custom widgets, session management)
- [ ] **Phase 5: Polish, Eval & Ship MVP** (Deployments, PostHog, Sentry, Rate limiting)
