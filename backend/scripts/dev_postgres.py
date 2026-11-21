"""Local PostgreSQL for development — no Docker or admin rights needed.

Runs the PostgreSQL binaries bundled in the `pgserver` pip package
(pip install -r requirements-dev.txt), with data in backend/.pgdata.

    python -m scripts.dev_postgres start    # start (idempotent) + create DB
    python -m scripts.dev_postgres stop
    python -m scripts.dev_postgres status

Use this URL in backend/.env:
    DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5433/coding_mentor

Listens on 127.0.0.1 only with trust auth — for local development only.
"""
import sys
from pathlib import Path

DEV_PORT = 5433
DEV_DB = "coding_mentor"
PGDATA = Path(__file__).resolve().parent.parent / ".pgdata"
DEV_URL = f"postgresql+asyncpg://postgres@127.0.0.1:{DEV_PORT}/{DEV_DB}"


def _server(cleanup_mode=None):
    try:
        import pgserver
        import pgserver.postgres_server as ps
    except ImportError:
        sys.exit("pgserver not installed: pip install -r requirements-dev.txt")
    ps.find_suitable_port = lambda address=None: DEV_PORT  # pin the port
    return pgserver.get_server(PGDATA, cleanup_mode=cleanup_mode)


def _uses_dev_db() -> bool:
    try:
        from config import settings
    except Exception:
        return True
    return f"127.0.0.1:{DEV_PORT}/" in settings.database_url or f"localhost:{DEV_PORT}/" in settings.database_url


def start() -> None:
    if not _uses_dev_db():
        print("DATABASE_URL points at an external database - not starting local Postgres.")
        return
    srv = _server()
    exists = srv.psql(f"SELECT 1 FROM pg_database WHERE datname = '{DEV_DB}';")
    if "(1 row)" not in exists:
        srv.psql(f"CREATE DATABASE {DEV_DB};")
        print(f"Created database {DEV_DB}")
    print(f"Local Postgres running: {DEV_URL}")


def stop() -> None:
    if not (PGDATA / "postmaster.pid").exists():
        print("Local Postgres is not running.")
        return
    _server(cleanup_mode="stop").cleanup()
    print("Local Postgres stopped.")


def status() -> None:
    running = (PGDATA / "postmaster.pid").exists()
    print(f"Local Postgres: {'running' if running else 'stopped'} ({DEV_URL})")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    {"start": start, "stop": stop, "status": status}.get(cmd, lambda: sys.exit(__doc__))()
