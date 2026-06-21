from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import UUID
from models import Session, User
import uuid
from typing import Optional, List, Dict, Any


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
        messages=[],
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
    """Get all sessions for a user, ordered by most recent."""
    result = await db.execute(
        select(Session)
        .where(Session.user_id == user_id)
        .order_by(Session.updated_at.desc())
    )
    return list(result.scalars().all())


async def update_session_messages(
    db: AsyncSession,
    session: Session,
    messages: List[Dict[str, Any]]
) -> Session:
    """Update session messages."""
    session.messages = messages
    await db.flush()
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