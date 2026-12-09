from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends, Body, BackgroundTasks, Query, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from typing import Optional
import json

from database import init_db, get_db, close_redis, async_session_maker, engine
from models import User, Session as SessionModel
from services.session_service import (
    get_or_create_user,
    get_or_create_session,
    get_session_by_key,
    get_user_sessions,
    list_user_sessions_page,
    add_message,
    get_session_messages,
    update_session_messages,
    update_session_context,
    delete_session,
    escalate_hint_level,
    set_hint_level,
    should_summarize,
    HintEscalationError,
    update_session_summary,
)
from auth import get_current_user_id
from rate_limiter import chat_rate_limit, api_rate_limit, public_rate_limit
from config import settings
from observability import setup_logging, setup_sentry
import logging

setup_logging(settings.log_level)
setup_sentry(settings)
logger = logging.getLogger(__name__)
from llm_router import (
    get_mentor_response,
    get_mentor_response_stream,
    summarize_conversation,
    LLMResult,
    SUMMARY_TOKEN_THRESHOLD,
    _approx_tokens,
)
from services.usage_service import record_usage
from contest import (
    parse_contest_input, fetch_leetcode_contest, fetch_codeforces_contest, build_contest_context,
    fetch_daily_question, seconds_until_midnight_utc, build_daily_contest, DAILY_CONTEST_INPUT,
)
from youtube_search import search_for_problem, get_problem_resources
from cache import (
    get_resources_cache, set_resources_cache, get_daily_cache, set_daily_cache,
    get_cached_videos, set_cached_videos,
)
from database import get_redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, text
from schemas import ContestLookupRequest, ContestResponse, ChatRequest, ChatResponse, SessionResponse, HintLevelRequest, HintLevelResponse, ResourcesRequest, ResourcesResponse, SessionPage, SESSION_KEY_PATTERN


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.dev_auth_bypass:
        logger.warning(
            "AUTH DISABLED: DEBUG=true and CLERK_SECRET_KEY is empty — every request "
            "is treated as 'dev_guest_user'. Never run this configuration in production."
        )
    elif not settings.clerk_secret_key:
        raise RuntimeError("CLERK_SECRET_KEY must be set when DEBUG is false.")
    await init_db()
    yield
    await close_redis()


from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

app = FastAPI(title="Coding Mentor Bot API", lifespan=lifespan)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    # Log the validation errors only — request bodies contain user messages.
    logger.info("422 validation error on %s: %s", request.url.path, exc.errors())
    return JSONResponse(status_code=422, content={"detail": exc.errors()})

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()],
    # Any localhost port only in debug (Vite may pick another port).
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?" if settings.debug else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
)


@app.get("/health")
def health():
    """Liveness: the process is up. Cheap; used by container healthchecks."""
    return {"status": "ok", "message": "Coding Mentor Bot is live 🚀"}


@app.get("/ready")
async def ready():
    """Readiness: dependencies reachable. 503 takes the instance out of rotation."""
    checks = {}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        logger.error("Readiness: database check failed: %s", e)
        checks["database"] = "error"
    redis_client = await get_redis()
    checks["redis"] = "ok" if redis_client is not None else "unavailable (memory fallback)"
    status = 200 if checks["database"] == "ok" else 503
    return JSONResponse(status_code=status, content={"status": "ok" if status == 200 else "degraded", **checks})


@app.post("/api/contest/lookup", response_model=ContestResponse)
async def contest_lookup(req: ContestLookupRequest, _: None = Depends(public_rate_limit)):
    # "Start with mentor" on the daily card puts "daily" in the contest box, so
    # searching it again must work too.
    if req.input.strip().lower() == DAILY_CONTEST_INPUT:
        data = await resolve_contest_input(req.input)
        if data is None:
            raise HTTPException(404, "Could not load today's daily problem")
        return data

    parsed = parse_contest_input(req.input)
    if not parsed:
        raise HTTPException(400, "Could not parse contest. Try 'LC weekly 435' or 'CF 950'")

    data = await fetch_parsed_contest(parsed)

    if isinstance(data, dict) and "error" in data:
        raise HTTPException(404, data["error"])

    return data


@app.get("/api/daily")
async def get_daily_question(_: None = Depends(public_rate_limit)):
    data, was_cached = await cached_daily_question()
    if "error" in data:
        raise HTTPException(404, data["error"])
    return {**data, "cached": was_cached}


async def cached_daily_question() -> tuple[dict, bool]:
    cached = await get_daily_cache()
    if cached:
        return cached, True
    data = await fetch_daily_question()
    if "error" not in data:
        await set_daily_cache(data, seconds_until_midnight_utc())
    return data, False


async def fetch_parsed_contest(parsed: dict):
    """Contest data (or {"error": ...}) for a parse_contest_input() result."""
    if parsed["platform"] == "leetcode":
        return await fetch_leetcode_contest(parsed["number"], parsed.get("type", "weekly"))
    return await fetch_codeforces_contest(parsed["number"])


async def resolve_contest_input(contest_input: str) -> dict | None:
    """Contest-shaped dict for 'LC 435' / 'CF 950' / 'daily', or None."""
    text_in = contest_input.strip()
    if text_in.lower() == DAILY_CONTEST_INPUT:
        daily, _ = await cached_daily_question()
        if "error" in daily:
            return None
        try:
            return await build_daily_contest(daily)
        except Exception as e:
            logger.warning("Daily contest context failed: %s", e)
            return None
    parsed = parse_contest_input(text_in)
    if not parsed:
        return None
    data = await fetch_parsed_contest(parsed)
    if isinstance(data, dict):
        return None if "error" in data else data
    return data.model_dump()


@app.post("/api/resources", response_model=ResourcesResponse)
async def fetch_resources(
    req: ResourcesRequest,
    user_id: str = Depends(api_rate_limit)
):
    cached = await get_resources_cache(req.platform, req.contest_id, req.problem_number)
    if cached:
        return {**cached, "cached": True}

    resources = await get_problem_resources(
        problem_title=req.problem_title,
        problem_slug=req.problem_slug,
        contest_name=req.contest_name,
        tags=req.tags,
    )

    await set_resources_cache(req.platform, req.contest_id, req.problem_number, resources)

    return {**resources, "cached": False}


# ── Helper: extract focused problem title from session + problem_number
def get_focused_problem(session, problem_number) -> str:
    """Returns 'Q3: Maximum Subarray Sum' or '' if not found."""
    if not session.contest_data or not problem_number:
        return ""
    problems = session.contest_data.get("problems", [])
    target = next(
        (p for p in problems if str(p.get("number", "")) == str(problem_number)), None
    )
    if target:
        return f"Q{target['number']}: {target['title']}"
    return ""


async def _prepare_chat(req: ChatRequest, db: AsyncSession, user_id: str):
    """Shared request path for both chat endpoints.

    Resolves user + session (ownership-checked), refreshes contest context,
    applies hint escalation, stores the user message, and returns what the
    LLM call needs.
    """
    user = await get_or_create_user(db, user_id)
    session = await get_or_create_session(db, user, req.session_id)
    if session.user_id != user.id:
        raise HTTPException(403, "Access forbidden: session belongs to another user")

    prev_contest = (session.contest_data or {}).get("contest")
    contest_data = await resolve_contest_input(req.contest_input) if req.contest_input else None
    if contest_data is None and session.contest_data and req.problem_number:
        # Restored session (the input box shows the contest title, which isn't
        # parseable): re-focus the contest we already stored.
        contest_data = session.contest_data
    if contest_data is not None:
        await update_session_context(
            db, session, build_contest_context(contest_data, req.problem_number), contest_data
        )

    new_contest = contest_data is not None and prev_contest is not None and contest_data.get("contest") != prev_contest
    if req.problem_number and (req.problem_number != session.focused_problem or new_contest):
        # New problem: hints start over (lowering is always allowed).
        if (session.focused_problem is not None or new_contest) and session.hint_level > 1:
            await set_hint_level(db, session, 1)
        session.focused_problem = req.problem_number

    if req.escalate_hint:
        try:
            await escalate_hint_level(db, session)
        except HintEscalationError as e:
            logger.info("Hint escalation refused for session %s: %s", session.session_key, e)

    # Extract focused problem AFTER contest context is updated
    focused_problem = get_focused_problem(session, req.problem_number)

    await add_message(db, session.id, role="user", content=req.message)
    conversation = await get_session_messages(db, session.id)

    llm_kwargs = dict(
        conversation=conversation,
        contest_context=session.contest_context,
        hint_level=session.hint_level,
        focused_problem=focused_problem,
        summary=session.summary,
        mode=req.mode,
        language=req.language,
    )
    return user, session, conversation, llm_kwargs


def _needs_summary(conversation: list[dict]) -> bool:
    """Summarize every N messages, but only once history is big enough that
    build_messages() will actually use the summary."""
    return should_summarize(conversation) and _approx_tokens(conversation) > SUMMARY_TOKEN_THRESHOLD * 0.75


async def _summarize_in_background(session_pk, user_pk, conversation: list[dict]) -> None:
    """Runs after the response is sent, with its own DB session."""
    try:
        summary, result = await summarize_conversation(conversation)
        async with async_session_maker() as db:
            await record_usage(db, result, "summary", user_pk, session_pk)
            if summary:
                await db.execute(
                    update(SessionModel).where(SessionModel.id == session_pk).values(summary=summary)
                )
            await db.commit()
    except Exception as e:
        logger.error("Background summarization failed: %s", e)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(chat_rate_limit)
):
    user, session, conversation, llm_kwargs = await _prepare_chat(req, db, user_id)

    response = await get_mentor_response(**llm_kwargs)
    result: LLMResult = response["result"]

    await add_message(db, session.id, role="assistant", content=result.reply, model=result.model)
    await record_usage(db, result, "chat", user.id, session.id)

    updated = conversation + [{"role": "assistant", "content": result.reply}]
    if _needs_summary(updated):
        background.add_task(_summarize_in_background, session.id, user.id, updated)

    videos = []
    if session.contest_data and req.problem_number:
        problems = session.contest_data.get("problems", [])
        target = next(
            (p for p in problems if str(p.get("number", "")) == str(req.problem_number)), None
        )
        if target:
            contest_name = session.contest_data.get("contest", "")
            videos = await cached_problem_videos(target["title"], contest_name)

    return {
        "reply": result.reply,
        "model": result.model,
        "videos": videos,
        "contest_context_loaded": bool(session.contest_context),
        "hint_level": session.hint_level,
    }


@app.post("/api/chat/stream")
async def chat_stream(
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(chat_rate_limit)
):
    user, session, conversation, llm_kwargs = await _prepare_chat(req, db, user_id)
    session_pk, user_pk = session.id, user.id
    contest_loaded = bool(session.contest_context)
    hint_level = session.hint_level
    # Commit now: the user message (and a newly created session) must be durable
    # before streaming, and the generator below writes with its own DB session.
    await db.commit()

    background = BackgroundTasks()

    async def generate():
        result = LLMResult()
        async for event in get_mentor_response_stream(**llm_kwargs):
            if event["done"]:
                result = event["result"]
                break
            yield f"data: {json.dumps({'chunk': event['chunk'], 'model': event['model'], 'done': False})}\n\n"

        async with async_session_maker() as wdb:
            await add_message(wdb, session_pk, role="assistant", content=result.reply, model=result.model)
            await record_usage(wdb, result, "chat", user_pk, session_pk)
            await wdb.commit()

        updated = conversation + [{"role": "assistant", "content": result.reply}]
        if _needs_summary(updated):
            background.add_task(_summarize_in_background, session_pk, user_pk, updated)

        yield f"data: {json.dumps({'chunk': '', 'model': result.model, 'done': True, 'contest_context_loaded': contest_loaded, 'hint_level': hint_level, 'interrupted': result.interrupted})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream", background=background)


async def cached_problem_videos(title: str, contest: str = "") -> list:
    """YouTube lookups are quota-expensive (5 channel searches = 500 units of a
    10k/day quota), so every caller goes through the shared cache."""
    cached = await get_cached_videos(title, contest)
    if cached is not None:
        return cached
    videos = await search_for_problem(title, contest)
    await set_cached_videos(title, contest, videos)
    return videos


@app.get("/api/videos")
async def get_videos(
    title: str = Query(..., min_length=1, max_length=200),
    contest: str = Query("", max_length=200),
    user_id: str = Depends(api_rate_limit),
):
    return {"videos": await cached_problem_videos(title, contest)}


@app.get("/api/session/{session_id}")
async def get_session(
    session_id: str = Path(pattern=SESSION_KEY_PATTERN),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    session = await get_session_by_key(db, session_id)
    if not session or session.user_id != user.id:
        return {"conversation": [], "contest_context": "", "hint_level": 1}

    conversation = await get_session_messages(db, session.id)
    return {
        "conversation": conversation,
        "contest_data": session.contest_data,
        "hint_level": session.hint_level,
        "focused_problem": session.focused_problem,
    }


@app.delete("/api/session/{session_id}")
async def clear_session(
    session_id: str = Path(pattern=SESSION_KEY_PATTERN),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    session = await get_session_by_key(db, session_id)
    if session and session.user_id == user.id:
        await delete_session(db, session_id)
    return {"cleared": True}


@app.post("/api/session/{session_id}/hint-level", response_model=HintLevelResponse)
async def bump_hint_level(
    session_id: str = Path(pattern=SESSION_KEY_PATTERN),
    body: dict | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id),
):
    """Raise by one (empty body) or set {"level": n}. Raising is earned: one
    level at a time, with a user message at the current level first (409)."""
    user = await get_or_create_user(db, user_id)
    session = await get_session_by_key(db, session_id)
    if not session:
        raise HTTPException(404, "Session not found — send a message first.")
    if session.user_id != user.id:
        raise HTTPException(403, "Access forbidden: session belongs to another user")
    try:
        if body and "level" in body:
            try:
                level = int(body["level"])
            except (TypeError, ValueError):
                raise HTTPException(422, "level must be an integer")
            await set_hint_level(db, session, level)
        else:
            await escalate_hint_level(db, session)
    except HintEscalationError as e:
        raise HTTPException(409, str(e))
    return {"hint_level": session.hint_level}


@app.get("/api/sessions", response_model=SessionPage)
async def list_sessions(
    limit: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None, max_length=200),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """Most-recent-first session summaries. Pass `next_cursor` back as `cursor`."""
    user = await get_or_create_user(db, user_id)
    try:
        items, next_cursor = await list_user_sessions_page(db, user.id, limit, cursor)
    except ValueError:
        raise HTTPException(400, "Invalid cursor")
    return {"sessions": items, "next_cursor": next_cursor}
