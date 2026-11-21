from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update, tuple_
import base64
from datetime import datetime
from models import Session, User, Message
import uuid
from typing import Optional, List, Dict, Any, Union


async def get_or_create_user(db: AsyncSession, clerk_user_id: str, email: str = None) -> User:
    """Get existing user or create new one from Clerk ID."""
    result = await db.execute(select(User).where(User.clerk_user_id == clerk_user_id))
    user = result.scalar_one_or_none()
    if user:
        if email and user.email != email:
            user.email = email
        return user

    user = User(clerk_user_id=clerk_user_id, email=email)
    db.add(user)
    await db.flush()
    return user


async def get_or_create_session(
    db: AsyncSession,
    user: User,
    session_key: str
) -> Session:
    """Get existing session or create new one."""
    result = await db.execute(
        select(Session).where(Session.session_key == session_key)
    )
    session = result.scalar_one_or_none()
    if session:
        return session

    session = Session(
        user_id=user.id,
        session_key=session_key,
        contest_context="",
        contest_data=None
    )
    db.add(session)
    await db.flush()
    return session


async def get_session_by_key(db: AsyncSession, session_key: str) -> Optional[Session]:
    """Get session by session key."""
    result = await db.execute(
        select(Session).where(Session.session_key == session_key)
    )
    return result.scalar_one_or_none()


async def get_user_sessions(db: AsyncSession, user_id: uuid.UUID) -> List[Session]:
    """Get all sessions for a user, ordered by most recent (no messages loaded)."""
    result = await db.execute(
        select(Session)
        .where(Session.user_id == user_id)
        .order_by(Session.updated_at.desc())
    )
    return list(result.scalars().all())


def encode_cursor(updated_at: datetime, session_id: uuid.UUID) -> str:
    raw = f"{updated_at.isoformat()}|{session_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Raises ValueError on a malformed cursor."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        ts, sid = base64.urlsafe_b64decode(padded.encode()).decode().split("|", 1)
        return datetime.fromisoformat(ts), uuid.UUID(sid)
    except Exception as e:
        raise ValueError("invalid cursor") from e


SESSION_TITLE_CHARS = 60


async def list_user_sessions_page(
    db: AsyncSession, user_id: uuid.UUID, limit: int = 20, cursor: Optional[str] = None
) -> tuple[list[dict], Optional[str]]:
    """Keyset-paginated session summaries, most recent activity first.

    Never loads message bodies beyond the title prefix.
    """
    first_user_msg = (
        select(func.substr(Message.content, 1, SESSION_TITLE_CHARS + 1))
        .where(Message.session_id == Session.id, Message.role == "user")
        .order_by(Message.seq)
        .limit(1)
        .correlate(Session)
        .scalar_subquery()
    )
    msg_count = (
        select(func.count(Message.id))
        .where(Message.session_id == Session.id)
        .correlate(Session)
        .scalar_subquery()
    )
    q = (
        select(Session, first_user_msg.label("first_msg"), msg_count.label("message_count"))
        .where(Session.user_id == user_id)
        .order_by(Session.updated_at.desc(), Session.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        ts, sid = decode_cursor(cursor)
        q = q.where(tuple_(Session.updated_at, Session.id) < tuple_(ts, sid))

    rows = (await db.execute(q)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = []
    for s, first_msg, count in rows:
        raw = (first_msg or "").lstrip()
        title = raw[:SESSION_TITLE_CHARS].strip()
        if len(raw) > SESSION_TITLE_CHARS:   # check before stripping: was it cut?
            title += "…"
        contest = s.contest_data.get("contest") if isinstance(s.contest_data, dict) else None
        items.append({
            "session_key": s.session_key,
            "title": title or "Empty session",
            "message_count": count,
            "contest": contest,
            "hint_level": s.hint_level,
            "created_at": s.created_at.isoformat(),
            "updated_at": s.updated_at.isoformat(),
        })
    next_cursor = encode_cursor(rows[-1][0].updated_at, rows[-1][0].id) if has_more and rows else None
    return items, next_cursor


async def add_message(
    db: AsyncSession,
    session_id: uuid.UUID,
    role: str,
    content: str,
    model: Optional[str] = None
) -> Message:
    """Atomic O(1) insert for a single message turn."""
    msg = Message(
        session_id=session_id,
        role=role,
        content=content,
        model=model
    )
    db.add(msg)
    await db.flush()
    # "Recent sessions" ordering = last activity, not last metadata change.
    await db.execute(
        update(Session).where(Session.id == session_id).values(updated_at=func.clock_timestamp())
    )
    return msg


async def get_session_messages(
    db: AsyncSession,
    session_id: uuid.UUID,
    limit: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Retrieve messages in chronological order formatted as dicts."""
    query = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.seq.asc())
    )
    if limit:
        query = query.limit(limit)
    result = await db.execute(query)
    messages = result.scalars().all()
    return [m.to_dict() for m in messages]


async def update_session_messages(
    db: AsyncSession,
    session: Session,
    messages: List[Dict[str, Any]]
) -> Session:
    """Backwards-compatible helper: ensures all messages in list exist in DB."""
    existing_messages = await get_session_messages(db, session.id)
    existing_len = len(existing_messages)
    # If new messages were appended to the list, insert only the new ones
    if len(messages) > existing_len:
        for msg in messages[existing_len:]:
            await add_message(
                db,
                session_id=session.id,
                role=msg.get("role", "user"),
                content=msg.get("content", ""),
                model=msg.get("model")
            )
    return session


async def update_session_context(
    db: AsyncSession,
    session: Session,
    contest_context: str,
    contest_data: Optional[Dict[str, Any]] = None
) -> Session:
    """Update session contest context and data."""
    session.contest_context = contest_context
    if contest_data:
        session.contest_data = contest_data
    await db.flush()
    return session


MAX_HINT_LEVEL = 3


class HintEscalationError(Exception):
    """Escalation refused; the message is safe to show to the user."""


async def _last_user_seq(db: AsyncSession, session_id: uuid.UUID) -> Optional[int]:
    return (await db.execute(
        select(func.max(Message.seq)).where(Message.session_id == session_id, Message.role == "user")
    )).scalar()


async def escalate_hint_level(db: AsyncSession, session: Session) -> Session:
    """Raise hint_level by exactly one.

    The Socratic contract: hints are earned. The user must have sent at least
    one message at the current level since the last escalation, and levels can
    only go up one at a time. Raises HintEscalationError otherwise.
    """
    if session.hint_level >= MAX_HINT_LEVEL:
        raise HintEscalationError("You're already at the maximum hint level.")
    last_user = await _last_user_seq(db, session.id)
    if last_user is None or (
        session.hint_escalated_after_seq is not None and last_user <= session.hint_escalated_after_seq
    ):
        raise HintEscalationError(
            "Tell the mentor what you tried at this hint level before asking for a bigger hint."
        )
    session.hint_level += 1
    session.hint_escalated_after_seq = last_user
    await db.flush()
    return session


async def set_hint_level(db: AsyncSession, session: Session, level: int) -> Session:
    """Lower the hint level freely; raising goes through escalate_hint_level()."""
    level = max(1, min(MAX_HINT_LEVEL, int(level)))
    if level > session.hint_level:
        if level != session.hint_level + 1:
            raise HintEscalationError("Hint levels go up one step at a time.")
        return await escalate_hint_level(db, session)
    session.hint_level = level
    await db.flush()
    return session


SUMMARIZE_EVERY = 10  # messages


def should_summarize(messages_or_count: Union[list, int]) -> bool:
    """True every 10 messages — caller is responsible for actually summarizing."""
    count = len(messages_or_count) if isinstance(messages_or_count, list) else messages_or_count
    return count > 0 and count % SUMMARIZE_EVERY == 0


async def update_session_summary(db: AsyncSession, session: Session, summary: str) -> Session:
    """Store generated conversation summary."""
    session.summary = summary
    await db.flush()
    return session


async def delete_session(db: AsyncSession, session_key: str) -> bool:
    """Delete a session."""
    result = await db.execute(
        select(Session).where(Session.session_key == session_key)
    )
    session = result.scalar_one_or_none()
    if session:
        await db.delete(session)
        await db.flush()
        return True
    return False