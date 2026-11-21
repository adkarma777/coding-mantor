"""One-time copy of the old SQLite dev database into PostgreSQL.

    cd backend
    alembic upgrade head                       # target schema must exist
    python -m scripts.sqlite_to_postgres       # default source: ./coding_mentor.db
    python -m scripts.sqlite_to_postgres --sqlite path/to/other.db --dry-run

Target is DATABASE_URL from .env. Safe to re-run: rows that already exist are
skipped. Messages are inserted in SQLite rowid order (true insert order), so
the new `seq` column reflects the real conversation order even where SQLite's
second-precision timestamps tie.
"""
import argparse
import asyncio
import json
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from database import engine
from models import Message, Session, User


def _uuid(v) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


def _ts(v) -> datetime:
    if v is None:
        return datetime.now(timezone.utc)
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite CURRENT_TIMESTAMP is UTC


def _json(v):
    if v is None or isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return None


def read_sqlite(path: Path) -> tuple[list, list, list]:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    users = [dict(r) for r in con.execute("SELECT * FROM users ORDER BY rowid")]
    sessions = [dict(r) for r in con.execute("SELECT * FROM sessions ORDER BY rowid")]
    messages = [dict(r) for r in con.execute("SELECT * FROM messages ORDER BY rowid")]
    con.close()
    return users, sessions, messages


async def copy(path: Path, dry_run: bool) -> None:
    users, sessions, messages = read_sqlite(path)
    print(f"SQLite: {len(users)} users, {len(sessions)} sessions, {len(messages)} messages")

    async with engine.begin() as conn:
        # Users: dedupe on clerk_user_id (the user may already have logged in on Postgres).
        for u in users:
            await conn.execute(
                insert(User.__table__).values(
                    id=_uuid(u["id"]), clerk_user_id=u["clerk_user_id"], email=u.get("email"),
                    created_at=_ts(u.get("created_at")), updated_at=_ts(u.get("updated_at")),
                ).on_conflict_do_nothing()
            )
        rows = await conn.execute(select(User.__table__.c.clerk_user_id, User.__table__.c.id))
        pg_user_id = {clerk: pid for clerk, pid in rows}
        sqlite_clerk = {_uuid(u["id"]): u["clerk_user_id"] for u in users}

        # Sessions: only sessions that are new to Postgres get their messages copied.
        copied_sessions: set[uuid.UUID] = set()
        for s in sessions:
            sid = _uuid(s["id"])
            owner = pg_user_id.get(sqlite_clerk.get(_uuid(s["user_id"])))
            if owner is None:
                print(f"  skip session {s['session_key']}: owner missing")
                continue
            res = await conn.execute(
                insert(Session.__table__).values(
                    id=sid, user_id=owner, session_key=s["session_key"],
                    contest_context=s.get("contest_context") or "",
                    contest_data=_json(s.get("contest_data")),
                    hint_level=s.get("hint_level") or 1,
                    summary=s.get("summary") or "",
                    created_at=_ts(s.get("created_at")), updated_at=_ts(s.get("updated_at")),
                ).on_conflict_do_nothing().returning(Session.__table__.c.id)
            )
            if res.scalar() is not None:
                copied_sessions.add(sid)

        n_msgs = 0
        for m in messages:  # rowid order -> seq assigned in true order
            if _uuid(m["session_id"]) not in copied_sessions:
                continue
            await conn.execute(
                insert(Message.__table__).values(
                    id=_uuid(m["id"]), session_id=_uuid(m["session_id"]),
                    role=m["role"], content=m["content"], model=m.get("model"),
                    created_at=_ts(m.get("created_at")),
                ).on_conflict_do_nothing()
            )
            n_msgs += 1

        print(f"Postgres: +{len(copied_sessions)} sessions, +{n_msgs} messages "
              f"({len(sessions) - len(copied_sessions)} sessions already present/skipped)")
        if dry_run:
            print("Dry run — rolling back.")
            await conn.rollback()
    await engine.dispose()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", default=str(Path(__file__).resolve().parent.parent / "coding_mentor.db"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    path = Path(args.sqlite)
    if not path.exists():
        sys.exit(f"SQLite file not found: {path}")
    asyncio.run(copy(path, args.dry_run))


if __name__ == "__main__":
    main()
