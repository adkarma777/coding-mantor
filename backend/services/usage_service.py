"""Persist LLM token usage / estimated cost."""
import logging
import uuid
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from llm_router import LLMResult
from models import LLMUsage

logger = logging.getLogger(__name__)


async def record_usage(
    db: AsyncSession,
    result: LLMResult,
    kind: str,
    user_id: Optional[uuid.UUID] = None,
    session_id: Optional[uuid.UUID] = None,
) -> None:
    """Add a usage row for a completed LLM call. Never raises."""
    if result.provider in ("none", "demo-mode") and not result.errors:
        return  # nothing was called
    try:
        async with db.begin_nested():  # savepoint: a failure here can't poison the request tx
            db.add(LLMUsage(
                user_id=user_id,
                session_id=session_id,
                kind=kind,
                provider=result.provider,
                model=result.model,
                input_tokens=result.input_tokens,
                cache_read_tokens=result.cache_read_tokens,
                cache_write_tokens=result.cache_write_tokens,
                output_tokens=result.output_tokens,
                cost_usd=round(result.estimated_cost_usd, 6),
                latency_ms=result.latency_ms,
                success=bool(result.reply) and result.provider != "demo-mode",
                interrupted=result.interrupted,
                error=" | ".join(result.errors)[:2000] or None,
            ))
    except Exception as e:  # usage logging must never break a chat reply
        logger.error("Failed to record LLM usage: %s", e)
