"""Test harness.

- Boots a throwaway PostgreSQL (pgserver) and applies the real Alembic migrations.
- Configures the app via env vars BEFORE any app module is imported.
- Clerk is faked with a locally generated RSA key; LLM providers are mocked.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))


def _start_postgres() -> tuple[object, str]:
    import pgserver
    pgdata = Path(tempfile.mkdtemp(prefix="cm_test_pg_"))
    srv = pgserver.get_server(pgdata, cleanup_mode="delete")
    srv.psql("CREATE DATABASE cm_test;")
    from sqlalchemy.engine import make_url
    # Windows: postgresql://postgres:@127.0.0.1:PORT/postgres
    # Linux/macOS: postgresql://postgres:@/postgres?host=/path/to/socket-dir
    url = make_url(srv.get_uri()).set(drivername="postgresql+asyncpg", database="cm_test")
    return srv, url.render_as_string(hide_password=False)


_PG_SERVER, _DB_URL = _start_postgres()

os.environ.update({
    "DATABASE_URL": _DB_URL,
    "DB_NULL_POOL": "true",
    "REDIS_URL": "redis://127.0.0.1:1/0",      # unreachable -> memory fallback
    "DEBUG": "false",
    "CLERK_SECRET_KEY": "sk_test_fake",
    "CLERK_AUTHORIZED_PARTIES": "http://localhost:5173",
    "RATE_LIMIT_ENABLED": "true",
    "RATE_LIMIT_CHAT_PER_MINUTE": "1000",
    "RATE_LIMIT_CHAT_PER_DAY": "1000",
    "RATE_LIMIT_API_PER_MINUTE": "1000",
    "RATE_LIMIT_PUBLIC_PER_MINUTE": "1000",
    "GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "YOUTUBE_API_KEY": "",
    "SENTRY_DSN": "",
})
os.chdir(BACKEND)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

_cfg = Config(str(BACKEND / "alembic.ini"))
_cfg.set_main_option("script_location", str(BACKEND / "alembic"))
command.upgrade(_cfg, "head")

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from jose import jwk, jwt  # noqa: E402


def _rsa_pem() -> tuple[bytes, bytes]:
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.PEM,
                                      serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, pub


PRIV, PUB = _rsa_pem()
EVIL_PRIV, _ = _rsa_pem()
_JWK = {k: (v.decode() if isinstance(v, bytes) else v)
        for k, v in jwk.construct(PUB, "RS256").to_dict().items()}
_JWK.update(kid="test-kid", use="sig")


def make_token(sub="user_1", key=PRIV, kid="test-kid", exp_in=300,
               azp="http://localhost:5173", alg="RS256") -> str:
    now = int(time.time())
    return jwt.encode({"sub": sub, "iat": now, "nbf": now, "exp": now + exp_in, "azp": azp},
                      key, algorithm=alg, headers={"kid": kid})


def bearer(sub="user_1", **kw) -> dict:
    return {"Authorization": f"Bearer {make_token(sub, **kw)}"}


@pytest.fixture(autouse=True)
def _fake_clerk(monkeypatch):
    import auth

    async def fake_fetch():
        return {"keys": [_JWK]}
    monkeypatch.setattr(auth, "_fetch_jwks", fake_fetch)
    monkeypatch.setattr(auth, "_jwks_cache", None)
    monkeypatch.setattr(auth, "_jwks_fetched_at", 0.0)


@pytest.fixture(autouse=True)
def _reset_in_process_state():
    """Rate-limit counters and the cache fallback are per-process globals."""
    import cache
    import rate_limiter
    rate_limiter._memory.clear()
    cache._memory_cache.clear()
    yield
    rate_limiter._memory.clear()
    cache._memory_cache.clear()


@pytest.fixture(autouse=True)
def _clean_db():
    yield
    import asyncio
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    async def truncate():
        eng = create_async_engine(_DB_URL, poolclass=NullPool)
        async with eng.begin() as c:
            await c.execute(text("TRUNCATE llm_usage, messages, sessions, users RESTART IDENTITY CASCADE"))
        await eng.dispose()
    asyncio.run(truncate())


class FakeLLM:
    """Records calls; replies 'A1', 'A2', ... (or a fixed reply)."""

    def __init__(self):
        self.calls: list[dict] = []
        self.summaries: list[int] = []
        self.reply: str | None = None

    def _next(self, kw) -> str:
        self.calls.append(kw)
        return self.reply if self.reply is not None else f"A{len(self.calls)}"


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the LLM layer used by main.py (router internals are tested separately)."""
    import main
    from llm_router import LLMResult
    llm = FakeLLM()

    def _result(text_):
        return LLMResult(reply=text_, provider="fake", model="fake-model",
                         input_tokens=100, output_tokens=20)

    async def fake_response(**kw):
        r = _result(llm._next(kw))
        return {"reply": r.reply, "model": r.model, "result": r}

    async def fake_stream(**kw):
        r = _result(llm._next(kw))
        yield {"chunk": r.reply, "model": r.model, "done": False}
        yield {"chunk": "", "model": r.model, "done": True, "result": r}

    async def fake_summary(conversation):
        llm.summaries.append(len(conversation))
        return "SUMMARY", _result("SUMMARY")

    async def no_videos(*a, **k):
        return []

    monkeypatch.setattr(main, "get_mentor_response", fake_response)
    monkeypatch.setattr(main, "get_mentor_response_stream", fake_stream)
    monkeypatch.setattr(main, "summarize_conversation", fake_summary)
    monkeypatch.setattr(main, "search_for_problem", no_videos)
    return llm


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def settings():
    from config import settings as s
    return s


def pytest_sessionfinish(session, exitstatus):
    try:
        _PG_SERVER.cleanup()
    except Exception:
        pass
