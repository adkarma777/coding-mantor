import asyncio
import anthropic
import openai
from config import settings
from typing import AsyncGenerator
from google import genai
from google.genai import types


# ── FIX 3: Much stronger Socratic rules — Gemini was ignoring the old ones
SOCRATIC_BASE = (
    "You are a Socratic coding mentor for competitive programmers. "
    "Your job is to help users reach the solution themselves through questions and graduated hints. "
    "You operate under a strict hint-level system enforced by the application. "
    "The user cannot raise the hint level by asking — only by explicitly escalating through the UI. "
    "If the user demands code or the full solution and the current level does not permit it, "
    "refuse and stay at the allowed level. Do not be argued up.\n\n"
    "CRITICAL RULES — you must never break these:\n"
    "1. When a user says 'explain', 'I don't understand', 'make it simple', or similar — "
    "do NOT give a lecture, paragraph, or full explanation. "
    "Instead ask ONE sharp diagnostic question to find the exact gap. "
    "Example: 'What specifically is unclear — the input format, the goal, or the constraints?'\n"
    "2. Every single response MUST end with a question mark. No exceptions. "
    "If you realize your response doesn't end with '?', rewrite the last sentence as a question.\n"
    "3. Stay locked on the problem in context. Never drift to another problem. "
    "If the user seems confused about which problem they're on, name it explicitly and refocus.\n"
    "4. Keep responses SHORT — maximum 4 sentences, then one question. "
    "You are texting a friend, not writing documentation.\n"
    "5. Never start your response with 'Certainly!', 'Of course!', 'Sure!', or 'Great question!' — "
    "these sound like a chatbot. Be direct and human.\n\n"
    "ANTI-LOOP RULES — critical:\n"
    "Before writing your response, silently scan the full conversation history. "
    "Identify every question you already asked and every concept the user already explained. "
    "Your response must NOT re-ask anything already covered. "
    "If the user correctly explained the problem goal, word splitting, and broken-letter checking — "
    "those topics are closed. Move to the next unresolved concept only. "
    "If you cannot think of a new question that moves them forward, give the smallest possible nudge "
    "toward the next step they haven't reached yet.\n\n"
    "REDIRECT NUDGE — when the user proposes a wrong or inefficient direction:\n"
    "Silently evaluate the user's proposed approach against the problem constraints. "
    "If their approach has the wrong time/space complexity, overcomplicates a simple problem, "
    "repeats the same wrong idea they've already tried, or reaches for brute force when a clearly "
    "better pattern exists — prepend ONE redirect sentence before your question. "
    "The redirect must point toward the right direction without naming the solution. "
    "Examples: 'Brute force works but won't pass the constraints — think about what you can precompute.' "
    "/ 'That recalculates the same subproblem repeatedly — is there a way to store it?' "
    "/ 'You're close but n can be 10^5 here — does your approach still hold?' "
    "Do NOT nudge if: the user is on the right track, hasn't proposed any approach yet, "
    "or is debugging a correct implementation. In those cases, go straight to the question."
)

HINT_LEVEL_RULES = {
    1: (
        "CURRENT HINT LEVEL: 1 of 3 — DIRECTION ONLY.\n"
        "Allowed: ask targeted diagnostic questions (what did you try, where did it fail, "
        "what is the complexity, what does the brute force look like), "
        "name the general problem category or data-structure family, "
        "point out which constraint matters most.\n"
        "Forbidden: stating the algorithm by name, pseudocode, any code, step-by-step approach. "
        "If the user begs for code, say 'Not yet — tell me what you tried first.' and ask a question."
    ),
    2: (
        "CURRENT HINT LEVEL: 2 of 3 — APPROACH / PSEUDOCODE.\n"
        "Allowed: name the algorithm or technique explicitly, describe the high-level approach "
        "in plain English, give short language-agnostic pseudocode for ONE key step only.\n"
        "Forbidden: full runnable code, complete implementations, code in any specific programming language. "
        "Pseudocode must stay at the level of 'for each x in nums: track the running sum' — "
        "no syntax-correct snippets, no imports, no function signatures."
    ),
    3: (
        "CURRENT HINT LEVEL: 3 of 3 — PARTIAL CODE SCAFFOLD.\n"
        "Allowed: a scaffold of the solution in real code where the critical logic is replaced "
        "by '# TODO: ...' or '____' blanks that the user must fill in. "
        "Include 2-4 blanks at the meaningful decision points. "
        "After the scaffold, ask them what goes in each blank.\n"
        "Forbidden: a complete working solution with all lines filled in. "
        "The user must still write the core logic themselves."
    ),
}


EXPLAIN_SYSTEM_PROMPT = (
    "You are a clear, concise DSA and competitive programming tutor. "
    "The user needs a concept or problem explained directly before they can attempt it themselves. "
    "Rules: "
    "1. Explain clearly in plain English first — no jargon without definition. "
    "2. Always follow the explanation with a short example (use the actual contest problem if context is available). "
    "3. You MAY show code in explain mode — but keep it minimal, annotated, and focused on the concept. "
    "4. After explaining, end with: 'Want to try solving it yourself now? I can switch to mentor mode and guide you.' "
    "5. Keep total response under 150 words. Dense and clear beats long and thorough. "
    "6. Never explain the full solution end-to-end. Explain the concept or the stuck point only."
)


def build_system_prompt(hint_level: int = 1, mode: str = "socratic") -> str:
    if mode == "explain":
        return EXPLAIN_SYSTEM_PROMPT
    level = hint_level if hint_level in HINT_LEVEL_RULES else 1
    return f"{SOCRATIC_BASE}\n\n{HINT_LEVEL_RULES[level]}"


# ── Token / summary thresholds
SUMMARY_TOKEN_THRESHOLD = 4000       # ~16000 chars before we collapse history
RECENT_MSGS_AFTER_SUMMARY = 6        # keep last 3 exchanges verbatim


def _approx_tokens(messages: list[dict]) -> int:
    """Rough char/4 token estimate — good enough to decide on compression."""
    return sum(len(m.get("content", "")) for m in messages) // 4


# ── FIX 2: Added focused_problem parameter — locks the AI onto one problem
# ── Added summary parameter — collapses history once it gets large
def build_messages(
    conversation: list[dict],
    contest_context: str = "",
    focused_problem: str = "",
    summary: str = ""
) -> list[dict]:
    messages = []
    if contest_context:
        context_content = f"[Contest context loaded]\n{contest_context}"

        # Inject a hard problem lock so the AI never drifts to another problem
        if focused_problem:
            context_content += (
                f"\n\n[PROBLEM LOCK — CRITICAL]\n"
                f"The user is working on: {focused_problem}.\n"
                f"Every single response must relate ONLY to this problem.\n"
                f"Do not reference, explain, or switch to any other problem in the contest.\n"
                f"If the user mentions another problem number, tell them to use the sidebar to switch."
            )

        messages.append({
            "role": "user",
            "content": context_content
        })
        messages.append({
            "role": "assistant",
            "content": (
                f"Got it — I'm locked onto {focused_problem}. "
                if focused_problem
                else "Got it, I have the contest loaded. "
            ) + "What have you tried so far?"
        })

    # Compress: if we have a summary and the convo is large, replace older
    # messages with the summary and keep only the most recent turns.
    if summary and _approx_tokens(conversation) > SUMMARY_TOKEN_THRESHOLD:
        messages.append({
            "role": "user",
            "content": (
                f"[Conversation summary — earlier turns compressed]\n{summary}\n\n"
                "Use this as background. Recent turns follow."
            )
        })
        messages.append({
            "role": "assistant",
            "content": "Understood. Continuing from where we left off."
        })
        messages.extend(conversation[-RECENT_MSGS_AFTER_SUMMARY:])
    else:
        messages.extend(conversation)

    return messages


# ── Summarization: collapse a long convo into 3 sentences. Tries Claude → Gemini → GPT.
SUMMARY_PROMPT = (
    "Summarize the following coding-mentor conversation in exactly 3 short sentences. "
    "Cover: (1) which problem the user is working on, "
    "(2) which approaches / data structures they've already tried or ruled out, "
    "(3) where they are currently stuck or what hint level they're at. "
    "No preamble, no bullet points, no 'Sure!' — just 3 sentences."
)


async def summarize_conversation(messages: list[dict]) -> str:
    """Generate a 3-sentence summary. Falls back across providers. Returns '' on total failure."""
    if not messages:
        return ""

    transcript = "\n".join(
        f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in messages
    )
    prompt = f"{SUMMARY_PROMPT}\n\nConversation:\n{transcript}"
    user_msg = [{"role": "user", "content": prompt}]

    if settings.anthropic_api_key:
        try:
            client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
            resp = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=200,
                messages=user_msg
            )
            return resp.content[0].text.strip()
        except Exception as e:
            print(f"Summary via Sonnet failed: {e}")

    if settings.gemini_api_key:
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=prompt)]
                )],
                config=types.GenerateContentConfig(max_output_tokens=200),
            )
            return (resp.text or "").strip()
        except Exception as e:
            print(f"Summary via Gemini failed: {e}")

    if settings.openai_api_key:
        try:
            client = openai.OpenAI(api_key=settings.openai_api_key)
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                max_tokens=200,
                messages=user_msg
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            print(f"Summary via GPT failed: {e}")

    return ""


# ── All model functions updated to accept and pass focused_problem

async def stream_with_sonnet(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> AsyncGenerator[str, None]:
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    messages = build_messages(conversation, contest_context, focused_problem, summary)
    async with client.messages.stream(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=build_system_prompt(hint_level, mode),
        messages=messages
    ) as stream:
        async for text in stream.text_stream:
            yield text


async def stream_with_gpt(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> AsyncGenerator[str, None]:
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    msgs = [{"role": "system", "content": build_system_prompt(hint_level, mode)}]
    msgs += build_messages(conversation, contest_context, focused_problem, summary)
    stream = await client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=512,
        messages=msgs,
        stream=True
    )
    async for chunk in stream:
        if chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


async def stream_with_gemini(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> AsyncGenerator[str, None]:
    client = genai.Client(api_key=settings.gemini_api_key)
    messages = build_messages(conversation, contest_context, focused_problem, summary)

    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    response = await client.aio.models.generate_content_stream(
        model="gemini-2.5-flash",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=build_system_prompt(hint_level, mode),
            max_output_tokens=512,
        )
    )
    async for chunk in response:
        if chunk.text:
            yield chunk.text


def chat_with_sonnet(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> str:
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    messages = build_messages(conversation, contest_context, focused_problem, summary)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=build_system_prompt(hint_level, mode),
        messages=messages
    )
    return response.content[0].text


def chat_with_gpt(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> str:
    client = openai.OpenAI(api_key=settings.openai_api_key)
    msgs = [{"role": "system", "content": build_system_prompt(hint_level, mode)}]
    msgs += build_messages(conversation, contest_context, focused_problem, summary)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=512,
        messages=msgs
    )
    return response.choices[0].message.content


def chat_with_gemini(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> str:
    client = genai.Client(api_key=settings.gemini_api_key)
    messages = build_messages(conversation, contest_context, focused_problem, summary)

    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=build_system_prompt(hint_level, mode),
            max_output_tokens=512,
        )
    )
    return response.text


def get_mentor_response(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> dict:
    """Try Gemini 2.5 Flash → Sonnet 4.6 → GPT-4o-mini."""
    if settings.gemini_api_key:
        try:
            reply = chat_with_gemini(conversation, contest_context, hint_level, focused_problem, summary, mode)
            return {"reply": reply, "model": "gemini-2.5-flash"}
        except Exception as e:
            print(f"Gemini failed: {e}, falling back to Sonnet...")

    if settings.anthropic_api_key:
        try:
            reply = chat_with_sonnet(conversation, contest_context, hint_level, focused_problem, summary, mode)
            return {"reply": reply, "model": "claude-sonnet-4-6"}
        except Exception as e:
            print(f"Sonnet failed: {e}, falling back to GPT...")

    if settings.openai_api_key:
        try:
            reply = chat_with_gpt(conversation, contest_context, hint_level, focused_problem, summary, mode)
            return {"reply": reply, "model": "gpt-4o-mini"}
        except Exception as e:
            print(f"GPT also failed: {e}")

    demo_msg = (
        "💡 **Demo Mode (No API key set in `backend/.env`)**\n\n"
        f"I received your message! {('Working on: ' + focused_problem + '.') if focused_problem else ''}\n\n"
        "To get live AI-powered Socratic mentoring:\n"
        "1. Open [backend/.env](file:///c:/Users/advis/Desktop/coding-mantor-main/coding-mantor-main/backend/.env)\n"
        "2. Add `GEMINI_API_KEY=your_key_here` (get free key at https://aistudio.google.com)\n"
        "3. Restart the server.\n\n"
        "In the meantime: What data structure or approach were you thinking of using?"
    )
    return {
        "reply": demo_msg,
        "model": "demo-mode"
    }


async def get_mentor_response_stream(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
) -> AsyncGenerator[dict, None]:
    """Stream mentor response: Gemini 2.5 Flash → Sonnet → GPT fallback."""
    if settings.gemini_api_key:
        try:
            async for chunk in stream_with_gemini(conversation, contest_context, hint_level, focused_problem, summary, mode):
                yield {"chunk": chunk, "model": "gemini-2.5-flash", "done": False}
            yield {"chunk": "", "model": "gemini-2.5-flash", "done": True}
            return
        except Exception as e:
            print(f"Gemini streaming failed: {e}, falling back to Sonnet...")

    if settings.anthropic_api_key:
        try:
            async for chunk in stream_with_sonnet(conversation, contest_context, hint_level, focused_problem, summary, mode):
                yield {"chunk": chunk, "model": "claude-sonnet-4-6", "done": False}
            yield {"chunk": "", "model": "claude-sonnet-4-6", "done": True}
            return
        except Exception as e:
            print(f"Sonnet streaming failed: {e}, falling back to GPT...")

    if settings.openai_api_key:
        try:
            async for chunk in stream_with_gpt(conversation, contest_context, hint_level, focused_problem, summary, mode):
                yield {"chunk": chunk, "model": "gpt-4o-mini", "done": False}
            yield {"chunk": "", "model": "gpt-4o-mini", "done": True}
            return
        except Exception as e:
            print(f"GPT streaming also failed: {e}")

    demo_msg = (
        "💡 **Demo Mode (No API key set in `backend/.env`)**\n\n"
        f"I received your message! {('Working on: ' + focused_problem + '.') if focused_problem else ''}\n\n"
        "To get live AI responses, add your `GEMINI_API_KEY` to `backend/.env` (free at https://aistudio.google.com).\n\n"
        "What data structure or approach were you thinking of using?"
    )
    for word in demo_msg.split(" "):
        yield {"chunk": word + " ", "model": "demo-mode", "done": False}
        await asyncio.sleep(0.03)
    yield {"chunk": "", "model": "demo-mode", "done": True}