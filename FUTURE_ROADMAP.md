j# Coding Mentor Bot - Future Roadmap

*Last updated: Thu Oct 22 2026*

> **Status update (2026-11-22):** Phase 1 (rate limiting) and Phase 2 (PostgreSQL) below are done.
> So are production Docker images, Sentry hooks, LLM cost tracking, earned hint levels and a test suite.
> See README.md and the git log for the current state. The tables below are kept for history.

---
## 🎯 Vision
A Socratic AI mentoring platform for competitive programmers that scales from individual local use to 100K+ concurrent users, providing personalized guidance through coded problems via graduated hint levels and Socratic questioning.

---
## 📋 Current State Assessment
**✅ Working:**
- FastAPI backend with SQLite, uvicorn
- React + Vite frontend with Tailwind CSS
- AI mentoring via Gemini → Claude → GPT fallbacks
- Socratic hint level system (1-3)
- Contest lookup (LeetCode + Codeforces)
- Daily coding challenge
- Session persistence (database-backed)
- Streaming responses via SSE

**⚠️ Partially Working:**
- Redis integration (code exists, server may not be running)
- Rate limiting (no active middleware)
- CDN (not configured)
- Load balancer (single instance only)
- PostgreSQL (configured in .env.example, not migrated)

**❌ Missing:**
- Spam protection / rate limiting
- Auto-scaling infrastructure
- CDN deployment
- Multi-instance architecture

---
## 🛠️ Phase 1: Stability & Rate Limiting (Current Week)
**Goal:** Protect the system and control costs

| # | Task | File(s) | Effort | Status |
|---|------|---------|--------|--------|
| 1 | Start Redis server (Docker or native) | - | 15 min | ✅ |
| 2 | Create `backend/rate_limiter.py` | rate_limiter.py | 30 min | ✅ |
| 3 | Add rate limit middleware to `main.py` | main.py | 30 min | ✅ |
| 4 | Test: 5 requests/min passes, 6th gets 429 | - | 15 min | ✅ |
| 5 | Extract user ID from Clerk token in rate limiter | auth.py, llm_router.py | 20 min | ⏳ |
| 6 | Add daily request quota per user | rate_limiter.py | 20 min | ⏳ |

**Success Criteria:**
- `/api/chat` returns 429 after 5 rapid requests from same user
- Rate limit resets after 60s TTL
- Dashboard shows rate limit status in UI

---
## 🚀 Phase 2: Database Migration (This Week)
**Goal:** Move from SQLite to PostgreSQL for concurrency

| # | Task | File(s) | Effort | Status |
|---|------|---------|--------|--------|
| 1 | Start PostgreSQL Docker: `docker run -d -p 5432:5432 postgres:15` | - | 5 min | ⏳ |
| 2 | Update `backend/.env`: `DATABASE_URL=postgresql+asyncpg://mentor:mentor@localhost:5432/coding_mentor` | .env | 5 min | ⏳ |
| 3 | Run `alembic upgrade head` | database.py, models.py | 10 min | ⏳ |
| 4 | Verify tables: users, sessions, messages | - | 10 min | ⏳ |
| 5 | Test chat endpoint with new PG URL | main.py, llm_router.py | 15 min | ⏳ |
| 6 | Update `database.py` pool settings for PostgreSQL | database.py | 20 min | ⏳ |
| 7 | Test: concurrent connections don't crash | - | 20 min | ⏳ |

**Success Criteria:**
- Backend starts with PostgreSQL URL
- All API endpoints work with PG backend
- Connection pool handles 20+ concurrent connections
- No SQLite-specific errors

---
## 🛡️ Phase 3: PgBouncer + Connection Pooling (Next Week)
**Goal:** Support 100K+ users with limited real DB connections

| # | Task | File(s) | Effort | Status |
|---|------|---------|--------|--------|
| 1 | Install PgBouncer (Docker: `docker -d -p 6543:6543 fog47/pgbouncer`) | - | 10 min | ⏳ |
| 2 | Create PgBouncer users config | pgbouncer.txt | 10 min | ⏳ |
| 3 | Update `backend/.env`: `DATABASE_URL=postgresql+asyncpg://mentor:mentor@localhost:6543/coding_mentor` | .env | 5 min | ⏳ |
| 3 | Update `database.py` pool: `pool_size=20, max_overflow=30` | database.py | 15 min | ⏳ |
| 4 | Test: 100 users connect via PgBouncer, only 20 real PG connections | - | 30 min | ⏳ |
| 5 | Verify: `SELECT pg_sleep(1)` doesn't block all connections | - | 20 min | ⏳ |

**Success Criteria:**
- PgBouncer sits between app and PostgreSQL
- 100+ logical connections map to 20 physical connections
- App works fine under connection pressure

---
## 🔀 Phase 4: Load Balancer (2 Weeks From Now)
**Goal:** Horizontal scaling across multiple backend instances

| # | Task | File(s) | Effort | Status |
|---|------|---------|--------|--------|
| 1 | Run 2 backend instances on ports 8001, 8002 | main.py (separate terminals) | 10 min | ⏳ |
| 2 | Install NGINX (Windows/Docker/WSL) | - | 30 min | ⏳ |
| 3 | Configure NGINX upstream pool: `upstream backend { server 127.0.0.1:8001; server 127.0.0.1:8002; least_conn; }` | nginx.conf | 20 min | ⏳ |
| 3 | Configure NGINX proxy_pass for `/api/*` and `/` | nginx.conf | 20 min | ⏳ |
| 4 | Set `X-Forwarded-For` headers trusted by FastAPI | main.py (trusted proxies) | 15 min | ⏳ |
| 5 | Test: Round-robin traffic distribution | - | 20 min | ⏳ |
| 6 | Add session affinity (ip_hash) if needed | nginx.conf | 15 min | ⏳ |

**Success Criteria:**
- NGINX distributes requests across both instances
- Both instances serve API responses identically
- SSE connections work through load balancer
- Session pins to specific instance (or is stateless)

---
## 🌐 Phase 5: Redis Cluster + CDN (3 Weeks From Now)
**Goal:** Global scaling and performance

| # | Task | File(s) | Effort | Status |
|---|------|---------|--------|--------|
| 1 | Enable Redis Cluster mode (3+ masters with replicas) | cache.py, redis config | 30 min | ⏳ |
| 2 | Migrate all cache keys to Redis Cluster | cache.py | 30 min | ⏳ |
| 3 | Configure Cloudflare CDN for domain | - | 30 min | ⏳ |
| 4 | `npm run build` → `dist/` → upload to CDN | frontend/ | 15 min | ⏳ |
| 5 | Update `frontend/.env`: `VITE_API_URL=https://domain.com` | frontend/.env | 5 min | ⏳ |
| 6 | Test: CDN serves assets, domain resolves correctly | - | 20 min | ⏳ |
| 7 | Set up SSL/HTTPS end-to-end | Cloudflare, NGINX | 30 min | ⏳ |

**Success Criteria:**
- CDN caches static assets globally
- API calls go through load balancer → Redis Cluster
- Latency reduced for global users
- HTTPS works end-to-end

---
## 📈 Phase 6: Auto-Scaling & Monitoring (1 Month From Now)
**Goal:** Production-ready observability and scaling

| # | Task | File(s) | Effort | Status |
|---|----|---------|--------|--------|
| 1 | Set up Prometheus + Grafana metrics | - | 1 hour | ⏳ |
| 2 | Add metrics endpoints to FastAPI (`/metrics`) | main.py | 30 min | ⏳ |
| 3 | Configure alerting (CPU > 70% → scale, error rate > 5%) | - | 30 min | ⏳ |
| 4 | Add logging structure (structlog, correlation IDs) | main.py, llm_router.py | 30 min | ⏳ |
| 5 | Set up log aggregation (Grafana Loki or ELK) | - | 1 hour | ⏳ |
| 6 | Configure Kubernetes HPA (Horizontal Pod Auto-scaler) | - | 2 hours | ⏳ |
| 7 | Test: Auto-scale from 2 → 5 instances under load | - | 1 hour | ⏳ |

**Success Criteria:**
- Dashboards show real-time metrics
- Alerts fire on thresholds
- System auto-scales based on load
- Debugging information is structured and useful

---
## 💡 Feature Ideas (Backlog)

| # | Feature | Description | Priority | Effort |
|---|---------|-------------|----------|--------|
| 1 | **Explain Mode** | Direct concept explanations (not just Socratic questions) | High | 2 weeks |
| 2 | **User Accounts + Saved Progress** | Clerk auth, per-user session history | Medium | 3 weeks |
| 3 | **Video Transcripts** | YouTube video summaries + key timestamps | Medium | 2 weeks |
| 4 | **Problem Search** | Search 10K+ LeetCode problems by tags, difficulty, topics | Medium | 4 weeks |
| 5 | **Hint Analytics** | Heatmaps of where users get stuck, common failure points | Low | 4 weeks |
| 6 | **Multi-contest support** | Biweekly contests, class contests, contest replay | Low | 3 weeks |
| 7 | **Mobile App** | React Native companion app | Low | 6 weeks |
| 8 | **AI Model Selection** | User chooses Gemini/Claude/GPT per session | Low | 2 weeks |
| 8 | **Export Chat History** | PDF/excel export of mentoring session | Low | 1 week |

---
## 🐛 Technical Debt

| # | Issue | Risk | Fix Version |
|---|-------|------|-------------|
| 1 | SQLite → PostgreSQL migration not yet done | Can't scale beyond ~20 concurrent users | Phase 2 |
| 2 | No rate limiting active | API cost overrun, potential abuse | Phase 1 |
| 3 | Single backend instance | No high availability | Phase 4 |
| 4 | Redis not fully integrated | Cache misses, fallback to memory | Phase 5 |
| 5 | No monitoring/observability | Blind spots in production | Phase 6 |
| 5 | SSE through load balancer untested | Broken streaming under scale | Phase 4 |

---
## 📦 Deployment Commands Cheat Sheet

```bash
# 1. Start Redis
redis-server --daemonize yes

# 2. Start PostgreSQL
docker run -d -p 5432:5432 -e POSTGRES_USER=mentor -e POSTGRES_PASSWORD=mentor -e POSTGRES_DB=coding_mentor postgres:15

# 3. Start PgBouncer
docker -d -p 6543:6543 fog47/pgbouncer

# 4. Apply DB migration
cd backend && alembic upgrade head

# 5. Run backend with new DB
cd backend && python -m uvicorn main:app --reload --port 8000 --host 127.0.0.1

# 6. Build frontend
cd frontend && npm run build

# 7. Run both backends
cd backend && python -m uvicorn main:app --reload --port 8001 --host 127.0.0.1 &
cd backend && python -m uvicorn main:app --reload --port 8002 --host 127.0.0.1 &

# 8. NGINX config test
nginx -t

# 9. Verify all services
python -c "import redis; r = redis.Redis(); print(r.ping())"
python -c "from sqlalchemy import create_engine; e = create_engine('postgresql+asyncpg://mentor:mentor@localhost:5432/coding_mentor'); print('PG connected')"
```

---
## 📞 Need Help?

**Priority order recommendation:**
1. **This week:** Rate limiter (protect costs)
2. **This week:** PostgreSQL migration (required for scale)
3. **Next week:** PgBouncer (connection pooling)
4. **2 weeks:** Load balancer (horizontal scaling)
5. **3 weeks:** CDN + Redis Cluster (performance)

**Quickest win:** Rate limiting (15 minutes, immediate cost protection)

**Hardest part:** Load balancer + SSE consistency (1-2 hours, needs NGINX config care)

---
*This roadmap will be updated as features are implemented. Check back for progress.*