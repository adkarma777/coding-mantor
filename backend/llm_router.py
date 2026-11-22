"""LLM routing: Socratic prompts + multi-provider fallback (Gemini, Claude, GPT).

Design:
- One shared async client per provider, with timeouts and SDK retries.
- Every provider is implemented once, as a stream; the blocking API just
  collects the stream.
- Fallback to the next provider happens ONLY if nothing has been emitted yet.
  A provider that fails mid-stream ends the reply with an interruption notice
  instead of restarting (which used to duplicate text).
- Token usage is captured per call (LLMResult) so callers can log cost.
- Prompt caching: explicit for Claude (top-level cache_control); Gemini and
  OpenAI cache long shared prefixes automatically.
"""
import logging
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator, AsyncIterator, Callable, Optional

import anthropic
import openai
from google import genai
from google.genai import types

from config import settings

logger = logging.getLogger(__name__)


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


CODE_LANGUAGES = ("Python", "C++", "Java", "JavaScript")


def _language_rule(language: str | None) -> str:
    if language not in CODE_LANGUAGES:
        return ""
    return f"\n\nWhen you show code, write it in {language} (the user's preferred language)."


def build_system_prompt(hint_level: int = 1, mode: str = "socratic", language: str | None = None) -> str:
    if mode == "explain":
        return EXPLAIN_SYSTEM_PROMPT + _language_rule(language)
    level = hint_level if hint_level in HINT_LEVEL_RULES else 1
    prompt = f"{SOCRATIC_BASE}\n\n{HINT_LEVEL_RULES[level]}"
    # Only level 3 allows real code; levels 1-2 stay language-agnostic.
    return prompt + _language_rule(language) if level == 3 else prompt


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

    # Provider APIs accept only role/content; DB rows also carry id/model/created_at.
    return [
        {"role": "assistant" if m.get("role") == "assistant" else "user", "content": m.get("content") or ""}
        for m in messages
    ]


# ── Summarization: collapse a long convo into 3 sentences. Tries Claude → Gemini → GPT.
SUMMARY_PROMPT = (
    "Summarize the following coding-mentor conversation in exactly 3 short sentences. "
    "Cover: (1) which problem the user is working on, "
    "(2) which approaches / data structures they've already tried or ruled out, "
    "(3) where they are currently stuck or what hint level they're at. "
    "No preamble, no bullet points, no 'Sure!' — just 3 sentences."
)




# ══════════════════════════════════════════════════════════════════════════════
# Providers
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class LLMResult:
    """Outcome of one LLM call. Token counts are split by billing rate."""
    reply: str = ""
    provider: str = "none"
    model: str = "none"
    input_tokens: int = 0          # uncached input, full price
    cache_read_tokens: int = 0     # input served from cache
    cache_write_tokens: int = 0    # input written to cache (Claude only)
    output_tokens: int = 0         # includes Gemini "thinking" tokens
    latency_ms: int = 0
    interrupted: bool = False      # provider failed after partial output
    errors: list[str] = field(default_factory=list)  # failed attempts, for logging

    @property
    def estimated_cost_usd(self) -> float:
        return estimate_cost(self.model, self.input_tokens, self.output_tokens,
                             self.cache_read_tokens, self.cache_write_tokens)


# USD per 1M tokens: (input, output, cache_read, cache_write).
# Claude prices are Anthropic list prices; Gemini/OpenAI are approximate —
# verify against the provider pricing pages and update here when they change.
MODEL_PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-sonnet-4-6": (3.00, 15.00, 0.30, 3.75),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "gemini-2.5-flash": (0.30, 2.50, 0.075, 0.0),
    "gpt-4o-mini": (0.15, 0.60, 0.075, 0.0),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int,
                  cache_read_tokens: int = 0, cache_write_tokens: int = 0) -> float:
    p = MODEL_PRICES.get(model)
    if not p:
        return 0.0
    return (input_tokens * p[0] + output_tokens * p[1]
            + cache_read_tokens * p[2] + cache_write_tokens * p[3]) / 1_000_000


# ── Shared clients (created lazily, reused across requests) ───────────────────
_anthropic_client: Optional[anthropic.AsyncAnthropic] = None
_openai_client: Optional[openai.AsyncOpenAI] = None
_gemini_client: Optional[genai.Client] = None


def _anthropic() -> anthropic.AsyncAnthropic:
    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    return _anthropic_client


def _openai() -> openai.AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = openai.AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    return _openai_client


def _gemini() -> genai.Client:
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_seconds * 1000)),
        )
    return _gemini_client


# A provider stream yields text and fills `usage` (an LLMResult) when done.
ProviderStream = Callable[[str, list[dict], int, "LLMResult"], AsyncIterator[str]]


async def _stream_anthropic(system: str, messages: list[dict], max_tokens: int,
                            usage: LLMResult) -> AsyncIterator[str]:
    async with _anthropic().messages.stream(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
        # Auto-cache the longest stable prefix (system + contest context + history).
        cache_control={"type": "ephemeral"},
    ) as stream:
        async for text in stream.text_stream:
            yield text
        final = await stream.get_final_message()
    u = final.usage
    usage.input_tokens = u.input_tokens or 0
    usage.cache_read_tokens = u.cache_read_input_tokens or 0
    usage.cache_write_tokens = u.cache_creation_input_tokens or 0
    usage.output_tokens = u.output_tokens or 0


async def _stream_openai(system: str, messages: list[dict], max_tokens: int,
                         usage: LLMResult) -> AsyncIterator[str]:
    stream = await _openai().chat.completions.create(
        model=settings.openai_model,
        max_completion_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, *messages],
        stream=True,
        stream_options={"include_usage": True},
    )
    async for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content
        if getattr(chunk, "usage", None):
            prompt = chunk.usage.prompt_tokens or 0
            details = getattr(chunk.usage, "prompt_tokens_details", None)
            cached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
            usage.input_tokens = prompt - cached
            usage.cache_read_tokens = cached
            usage.output_tokens = chunk.usage.completion_tokens or 0


async def _stream_gemini(system: str, messages: list[dict], max_tokens: int,
                         usage: LLMResult) -> AsyncIterator[str]:
    contents = [
        types.Content(role="user" if m["role"] == "user" else "model",
                      parts=[types.Part.from_text(text=m["content"])])
        for m in messages
    ]
    response = await _gemini().aio.models.generate_content_stream(
        model=settings.gemini_model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            thinking_config=types.ThinkingConfig(thinking_budget=settings.gemini_thinking_budget),
        ),
    )
    meta = None
    async for chunk in response:
        if chunk.text:
            yield chunk.text
        if chunk.usage_metadata:
            meta = chunk.usage_metadata
    if meta:
        prompt = meta.prompt_token_count or 0
        cached = meta.cached_content_token_count or 0
        usage.input_tokens = prompt - cached
        usage.cache_read_tokens = cached
        usage.output_tokens = (meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)


def _providers() -> list[tuple[str, str, ProviderStream]]:
    """Configured providers in fallback order: (name, model, stream_fn)."""
    table = {
        "gemini": (settings.gemini_api_key, settings.gemini_model, _stream_gemini),
        "anthropic": (settings.anthropic_api_key, settings.anthropic_model, _stream_anthropic),
        "openai": (settings.openai_api_key, settings.openai_model, _stream_openai),
    }
    out = []
    for name in (n.strip().lower() for n in settings.llm_provider_order.split(",")):
        if name in table and table[name][0]:
            out.append((name, table[name][1], table[name][2]))
    return out


INTERRUPTED_NOTICE = "\n\n_(The response was interrupted — please send your message again.)_"


async def stream_with_fallback(system: str, messages: list[dict], max_tokens: int,
                               result: LLMResult) -> AsyncIterator[str]:
    """Yield text from the first provider that works.

    Falls back only before the first chunk. `result` is filled in place
    (provider, model, usage, reply, latency, interrupted, errors).
    """
    start = time.monotonic()
    for name, model, fn in _providers():
        emitted = False
        attempt = LLMResult(provider=name, model=model)
        try:
            async for text in fn(system, messages, max_tokens, attempt):
                if not text:
                    continue
                emitted = True
                result.reply += text
                result.provider, result.model = name, model
                yield text
        except Exception as e:  # noqa: BLE001 — any provider failure triggers fallback
            msg = f"{name}/{model}: {type(e).__name__}: {e}"
            result.errors.append(msg)
            if not emitted:
                logger.warning("LLM provider failed before output, falling back — %s", msg)
                continue
            logger.error("LLM provider failed mid-stream — %s", msg)
            result.interrupted = True
            result.reply += INTERRUPTED_NOTICE
            yield INTERRUPTED_NOTICE
        if emitted:
            result.input_tokens = attempt.input_tokens
            result.cache_read_tokens = attempt.cache_read_tokens
            result.cache_write_tokens = attempt.cache_write_tokens
            result.output_tokens = attempt.output_tokens
            result.latency_ms = int((time.monotonic() - start) * 1000)
            return
        # Provider finished without any text: treat as a failure, try the next.
        result.errors.append(f"{name}/{model}: empty response")
        logger.warning("LLM provider %s returned an empty response, falling back", name)

    result.latency_ms = int((time.monotonic() - start) * 1000)


# ══════════════════════════════════════════════════════════════════════════════
# Public API
# ══════════════════════════════════════════════════════════════════════════════

def _demo_message(focused_problem: str) -> str:
    working_on = f"Working on: {focused_problem}. " if focused_problem else ""
    return (
        "💡 **Demo mode — no LLM provider is available.**\n\n"
        f"{working_on}"
        "Add `GEMINI_API_KEY` (free at https://aistudio.google.com), "
        "`ANTHROPIC_API_KEY` or `OPENAI_API_KEY` to `backend/.env` and restart the server.\n\n"
        "In the meantime: what data structure or approach were you thinking of using?"
    )


async def get_mentor_response_stream(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
    language: str | None = None,
) -> AsyncGenerator[dict, None]:
    """Yield {"chunk", "model", "done": False} events, then one final
    {"chunk": "", "model", "done": True, "result": LLMResult}."""
    system = build_system_prompt(hint_level, mode, language)
    messages = build_messages(conversation, contest_context, focused_problem, summary)
    result = LLMResult()

    async for text in stream_with_fallback(system, messages, settings.llm_max_output_tokens, result):
        yield {"chunk": text, "model": result.model, "done": False}

    if not result.reply:
        if result.errors:
            logger.error("All LLM providers failed: %s", " | ".join(result.errors))
        result.model = result.provider = "demo-mode"
        result.reply = _demo_message(focused_problem)
        yield {"chunk": result.reply, "model": "demo-mode", "done": False}

    yield {"chunk": "", "model": result.model, "done": True, "result": result}


async def get_mentor_response(
    conversation: list[dict],
    contest_context: str = "",
    hint_level: int = 1,
    focused_problem: str = "",
    summary: str = "",
    mode: str = "socratic",
    language: str | None = None,
) -> dict:
    """Blocking variant: {"reply", "model", "result": LLMResult}."""
    result = LLMResult()
    async for event in get_mentor_response_stream(
        conversation, contest_context, hint_level, focused_problem, summary, mode, language
    ):
        if event["done"]:
            result = event["result"]
    return {"reply": result.reply, "model": result.model, "result": result}


async def summarize_conversation(messages: list[dict]) -> tuple[str, LLMResult]:
    """3-sentence summary of a conversation. Returns ("", result) on failure."""
    result = LLMResult()
    if not messages:
        return "", result
    transcript = "\n".join(
        f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in messages
    )
    prompt = [{"role": "user", "content": f"{SUMMARY_PROMPT}\n\nConversation:\n{transcript}"}]
    async for _ in stream_with_fallback("You summarize tutoring conversations.", prompt, 300, result):
        pass
    if result.interrupted:
        return "", result
    return result.reply.strip(), result
