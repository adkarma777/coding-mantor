from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from typing import Optional
import asyncio
import json

from database import init_db, get_db, close_redis
from models import User, Session as SessionModel
from services.session_service import (
    get_or_create_user,
    get_or_create_session,
    get_session_by_key,
    get_user_sessions,
    update_session_messages,
    update_session_context,
    delete_session,
    escalate_hint_level,
    set_hint_level,
    should_summarize,
    update_session_summary,
)
from auth import get_current_user_id
from llm_router import get_mentor_response, get_mentor_response_stream, summarize_conversation
from contest import parse_contest_input, fetch_leetcode_contest, fetch_codeforces_contest, build_contest_context, fetch_daily_question, seconds_until_midnight_utc
from youtube_search import search_for_problem, get_problem_resources
from cache import get_resources_cache, set_resources_cache, get_daily_cache, set_daily_cache
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from schemas import ContestLookupRequest, ContestResponse, ChatRequest, ChatResponse, SessionResponse, HintLevelRequest, HintLevelResponse, ResourcesRequest, ResourcesResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield
    await close_redis()


app = FastAPI(title="Coding Mentor Bot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "message": "Coding Mentor Bot is live 🚀"}


@app.post("/api/contest/lookup", response_model=ContestResponse)
async def contest_lookup(req: ContestLookupRequest):
    parsed = parse_contest_input(req.input)
    if not parsed:
        raise HTTPException(400, "Could not parse contest. Try 'LC weekly 435' or 'CF 950'")

    if parsed["platform"] == "leetcode":
        data = await fetch_leetcode_contest(parsed["number"])
    else:
        data = await fetch_codeforces_contest(parsed["number"])

    if isinstance(data, dict) and "error" in data:
        raise HTTPException(404, data["error"])

    return data


@app.get("/api/daily")
async def get_daily_question():
    cached = await get_daily_cache()
    if cached:
        return {**cached, "cached": True}

    data = await fetch_daily_question()
    if "error" in data:
        raise HTTPException(404, data["error"])

    ttl = seconds_until_midnight_utc()
    await set_daily_cache(data, ttl)

    return {**data, "cached": False}


@app.post("/api/resources", response_model=ResourcesResponse)
async def fetch_resources(
    req: ResourcesRequest,
    user_id: str = Depends(get_current_user_id)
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


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    session = await get_or_create_session(db, user, req.session_id)

    if req.contest_input:
        parsed = parse_contest_input(req.contest_input)
        if parsed:
            if parsed["platform"] == "leetcode":
                contest_data = await fetch_leetcode_contest(parsed["number"])
            else:
                contest_data = await fetch_codeforces_contest(parsed["number"])

            if not (isinstance(contest_data, dict) and "error" in contest_data):
                await update_session_context(
                    db, session,
                    build_contest_context(contest_data, req.problem_number),
                    contest_data.model_dump() if not isinstance(contest_data, dict) else contest_data
                )

    if req.escalate_hint:
        await escalate_hint_level(db, session)

    # ── FIX 2: Extract focused problem AFTER contest context is updated
    focused_problem = get_focused_problem(session, req.problem_number)

    messages = session.messages
    messages.append({"role": "user", "content": req.message})

    result = await asyncio.to_thread(
        get_mentor_response,
        conversation=messages,
        contest_context=session.contest_context,
        hint_level=session.hint_level,
        focused_problem=focused_problem,
        summary=session.summary,
        mode=req.mode,
    )

    messages.append({"role": "assistant", "content": result["reply"]})
    await update_session_messages(db, session, messages)

    # ── Summarize every 10 messages so future prompts stay small
    if should_summarize(messages):
        new_summary = await summarize_conversation(messages)
        if new_summary:
            await update_session_summary(db, session, new_summary)

    videos = []
    if session.contest_data and req.problem_number:
        problems = session.contest_data.get("problems", [])
        target = next(
            (p for p in problems if str(p["number"]) == str(req.problem_number)), None
        )
        if target:
            contest_name = session.contest_data.get("contest", "")
            videos = await search_for_problem(target["title"], contest_name)

    return {
        "reply": result["reply"],
        "model": result["model"],
        "videos": videos,
        "contest_context_loaded": bool(session.contest_context),
        "hint_level": session.hint_level,
    }


@app.post("/api/chat/stream")
async def chat_stream(
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    session = await get_or_create_session(db, user, req.session_id)

    if req.contest_input:
        parsed = parse_contest_input(req.contest_input)
        if parsed:
            if parsed["platform"] == "leetcode":
                contest_data = await fetch_leetcode_contest(parsed["number"])
            else:
                contest_data = await fetch_codeforces_contest(parsed["number"])

            if not (isinstance(contest_data, dict) and "error" in contest_data):
                await update_session_context(
                    db, session,
                    build_contest_context(contest_data, req.problem_number),
                    contest_data.model_dump() if not isinstance(contest_data, dict) else contest_data
                )

    if req.escalate_hint:
        await escalate_hint_level(db, session)

    # ── FIX 2: Extract focused problem AFTER contest context is updated
    focused_problem = get_focused_problem(session, req.problem_number)

    messages = session.messages
    messages.append({"role": "user", "content": req.message})
    current_hint_level = session.hint_level
    current_summary = session.summary

    async def generate():
        full_reply = ""
        final_model = "none"
        async for chunk_data in get_mentor_response_stream(
            conversation=messages,
            contest_context=session.contest_context,
            hint_level=current_hint_level,
            focused_problem=focused_problem,   # ── PASS IT
            summary=current_summary,           # ── PASS prior summary if any
            mode=req.mode,
        ):
            full_reply += chunk_data["chunk"]
            final_model = chunk_data["model"]
            yield f"data: {json.dumps({'chunk': chunk_data['chunk'], 'model': chunk_data['model'], 'done': chunk_data['done']})}\n\n"

        messages.append({"role": "assistant", "content": full_reply})
        await update_session_messages(db, session, messages)

        # ── Summarize every 10 messages so future prompts stay small
        if should_summarize(messages):
            new_summary = await summarize_conversation(messages)
            if new_summary:
                await update_session_summary(db, session, new_summary)

        videos = []
        if session.contest_data and req.problem_number:
            problems = session.contest_data.get("problems", [])
            target = next(
                (p for p in problems if str(p["number"]) == str(req.problem_number)), None
            )
            if target:
                contest_name = session.contest_data.get("contest", "")
                videos = await search_for_problem(target["title"], contest_name)

        yield f"data: {json.dumps({'chunk': '', 'model': final_model, 'done': True, 'videos': videos, 'contest_context_loaded': bool(session.contest_context), 'hint_level': current_hint_level})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/api/videos")
async def get_videos(
    title: str,
    contest: str = "",
    user_id: str = Depends(get_current_user_id),
):
    videos = await search_for_problem(title, contest)
    return {"videos": videos}


@app.get("/api/session/{session_id}")
async def get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    session = await get_session_by_key(db, session_id)
    if not session or session.user_id != user.id:
        return {"conversation": [], "contest_context": "", "hint_level": 1}
    return {
        "conversation": session.messages,
        "contest_data": session.contest_data,
        "hint_level": session.hint_level,
    }


@app.delete("/api/session/{session_id}")
async def clear_session(
    session_id: str,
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
    session_id: str,
    body: dict | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id),
):
    user = await get_or_create_user(db, user_id)
    session = await get_session_by_key(db, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(404, "Session not found")
    if body and "level" in body:
        await set_hint_level(db, session, int(body["level"]))
    else:
        await escalate_hint_level(db, session)
    return {"hint_level": session.hint_level}


@app.get("/api/sessions")
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    user = await get_or_create_user(db, user_id)
    sessions = await get_user_sessions(db, user.id)
    return [
        {
            "id": str(s.id),
            "session_key": s.session_key,
            "messages": s.messages,
            "contest_context": s.contest_context,
            "contest_data": s.contest_data,
            "hint_level": s.hint_level,
            "created_at": s.created_at.isoformat(),
            "updated_at": s.updated_at.isoformat(),
        }
        for s in sessions
    ]