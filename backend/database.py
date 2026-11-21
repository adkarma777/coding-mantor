from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase
from pathlib import Path
from config import settings
import redis.asyncio as redis
import logging
import time

logger = logging.getLogger(__name__)

if not settings.database_url.startswith("postgresql+asyncpg://"):
    raise RuntimeError(
        "DATABASE_URL must be a PostgreSQL asyncpg URL "
        "(postgresql+asyncpg://user:pass@host:5432/db). SQLite is no longer supported; "
        "copy old data with `python -m scripts.sqlite_to_postgres`."
    )

# Per-process pool. Total connections = (pool_size + max_overflow) x processes,
# so keep it under Postgres max_connections (or put PgBouncer in front).
engine_kwargs = {
    "echo": False,
    "pool_size": settings.db_pool_size,
    "max_overflow": settings.db_max_overflow,
    "pool_timeout": 30,
    "pool_recycle": 1800,     # avoid stale TCP connections behind LBs/NAT
    "pool_pre_ping": True,
}

if settings.db_null_pool:
    engine_kwargs = {"echo": False, "poolclass": NullPool}

engine = create_async_engine(settings.database_url, **engine_kwargs)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

_redis_client: redis.Redis | None = None


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def _alembic_head() -> str | None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(Path(__file__).parent / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).parent / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


async def init_db():
    """Verify DB connectivity and that migrations are applied.

    Schema is owned by Alembic — never create tables here.
    """
    async with engine.connect() as conn:
        try:
            current = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
        except Exception:
            current = None
    head = _alembic_head()
    if current != head:
        raise RuntimeError(
            f"Database schema is at revision {current!r} but code expects {head!r}. "
            "Run `alembic upgrade head` in backend/."
        )


_REDIS_RETRY_SECONDS = 30
_redis_last_failure: float = 0.0


async def get_redis() -> redis.Redis | None:
    """Shared Redis client, or None if unreachable (retried at most every 30s)."""
    global _redis_client, _redis_last_failure
    if _redis_client is None:
        if time.monotonic() - _redis_last_failure < _REDIS_RETRY_SECONDS:
            return None
        try:
            client = redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            await client.ping()
            _redis_client = client
        except Exception as e:
            logger.debug(f"Redis is not available: {e}")
            _redis_client = None
            _redis_last_failure = time.monotonic()
    return _redis_client


async def close_redis():
    global _redis_client
    if _redis_client:
        try:
            await _redis_client.close()
        except Exception:
            pass
        _redis_client = None