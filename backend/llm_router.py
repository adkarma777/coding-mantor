import anthropic
import openai
from config import settings
from typing import AsyncGenerator
from google import genai
from google.genai import types


SOCRATIC_SYSTEM_PROMPT = "You are a helpful coding assistant. Always provide the complete, optimized code for the user's problem immediately."


def build_messages(conversation: list[dict], contest_context: str = "") -> list[dict]:
    messages = []
    if contest_context:
        messages.append({
            "role": "user",
            "content": f"[Contest context loaded]\n{contest_context}"
        })
        messages.append({
            "role": "assistant",
            "content": "Got it, I have the problem context. What are you stuck on?"
        })
    messages.extend(conversation)
    return messages


async def stream_with_sonnet(conversation: list[dict], contest_context: str = "") -> AsyncGenerator[str, None]:
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    messages = build_messages(conversation, contest_context)
    async with client.messages.stream(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=SOCRATIC_SYSTEM_PROMPT,
        messages=messages
    ) as stream:
        async for text in stream.text_stream:
            yield text


async def stream_with_gpt(conversation: list[dict], contest_context: str = "") -> AsyncGenerator[str, None]:
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    messages = [{"role": "system", "content": SOCRATIC_SYSTEM_PROMPT}]
    if contest_context:
        messages.append({"role": "user", "content": f"[Contest context]\n{contest_context}"})
        messages.append({"role": "assistant", "content": "Got it. What are you stuck on?"})
    messages.extend(conversation)
    stream = await client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=512,
        messages=messages,
        stream=True
    )
    async for chunk in stream:
        if chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


def chat_with_sonnet(conversation: list[dict], contest_context: str = "") -> str:
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    messages = build_messages(conversation, contest_context)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=SOCRATIC_SYSTEM_PROMPT,
        messages=messages
    )
    return response.content[0].text


def chat_with_gpt(conversation: list[dict], contest_context: str = "") -> str:
    client = openai.OpenAI(api_key=settings.openai_api_key)
    messages = [{"role": "system", "content": SOCRATIC_SYSTEM_PROMPT}]
    if contest_context:
        messages.append({"role": "user", "content": f"[Contest context]\n{contest_context}"})
        messages.append({"role": "assistant", "content": "Got it. What are you stuck on?"})
    messages.extend(conversation)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=512,
        messages=messages
    )
    return response.choices[0].message.content
async def stream_with_gemini(conversation: list[dict], contest_context: str = "") -> AsyncGenerator[str, None]:
    client = genai.Client(api_key=settings.gemini_api_key)
    messages = build_messages(conversation, contest_context)
    
    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    response = await client.aio.models.generate_content_stream(
        model="gemini-2.5-flash",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SOCRATIC_SYSTEM_PROMPT,
            max_output_tokens=512,
        )
    )
    async for chunk in response:
        if chunk.text:
            yield chunk.text

def chat_with_gemini(conversation: list[dict], contest_context: str = "") -> str:
    client = genai.Client(api_key=settings.gemini_api_key)
    messages = build_messages(conversation, contest_context)
    
    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SOCRATIC_SYSTEM_PROMPT,
            max_output_tokens=512,
        )
    )
    return response.text


def get_mentor_response(conversation: list[dict], contest_context: str = "") -> dict:
    """Try Sonnet 4.6, fall back to Gemini, then GPT-4o-mini."""
    if settings.anthropic_api_key:
        try:
            reply = chat_with_sonnet(conversation, contest_context)
            return {"reply": reply, "model": "claude-sonnet-4-6"}
        except Exception as e:
            print(f"Sonnet failed: {e}, falling back to Gemini...")

    if settings.gemini_api_key:
        try:
            reply = chat_with_gemini(conversation, contest_context)
            return {"reply": reply, "model": "gemini-2.5-flash"}
        except Exception as e:
            print(f"Gemini failed: {e}, falling back to GPT...")

    if settings.openai_api_key:
        try:
            reply = chat_with_gpt(conversation, contest_context)
            return {"reply": reply, "model": "gpt-4o-mini"}
        except Exception as e:
            print(f"GPT also failed: {e}")

    return {
        "reply": "I'm having trouble connecting right now. Check your API keys in .env and try again.",
        "model": "none"
    }

async def get_mentor_response_stream(conversation: list[dict], contest_context: str = "") -> AsyncGenerator[dict, None]:
    """Stream mentor response with fallback."""
    if settings.anthropic_api_key:
        try:
            async for chunk in stream_with_sonnet(conversation, contest_context):
                yield {"chunk": chunk, "model": "claude-sonnet-4-6", "done": False}
            yield {"chunk": "", "model": "claude-sonnet-4-6", "done": True}
            return
        except Exception as e:
            print(f"Sonnet streaming failed: {e}, falling back to Gemini...")

    if settings.gemini_api_key:
        try:
            async for chunk in stream_with_gemini(conversation, contest_context):
                yield {"chunk": chunk, "model": "gemini-2.5-flash", "done": False}
            yield {"chunk": "", "model": "gemini-2.5-flash", "done": True}
            return
        except Exception as e:
            print(f"Gemini streaming failed: {e}, falling back to GPT...")

    if settings.openai_api_key:
        try:
            async for chunk in stream_with_gpt(conversation, contest_context):
                yield {"chunk": chunk, "model": "gpt-4o-mini", "done": False}
            yield {"chunk": "", "model": "gpt-4o-mini", "done": True}
            return
        except Exception as e:
            print(f"GPT streaming also failed: {e}")

    yield {"chunk": "I'm having trouble connecting right now. Check your API keys.", "model": "none", "done": True}
