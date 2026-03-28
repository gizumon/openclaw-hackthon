"""
LLM provider: Google Gemini API
Reference: https://ai.google.dev/gemini-api/docs/
"""
import asyncio
import logging
from collections.abc import AsyncGenerator

from google import genai
from google.genai import types

from ...config import config
from ...models.conversation import CallSession, Role, to_api_messages
from ..base import split_sentences

logger = logging.getLogger(__name__)

_client = genai.Client(api_key=config.GOOGLE_API_KEY)

MODEL = "gemini-2.5-flash"


async def generate_response(session: CallSession) -> AsyncGenerator[str, None]:
    """Stream Gemini response, yielding sentence-level chunks for TTS."""
    gemini_contents = _to_gemini_contents(session)

    try:
        async for sentence in _stream_sentences(session.system_prompt, gemini_contents):
            yield sentence
    except Exception as e:
        logger.error(f"Gemini LLM error: {e}")
        yield "申し訳ありません、エラーが発生しました。"


def _to_gemini_contents(session: CallSession) -> list[types.Content]:
    """Convert CallSession messages to Gemini Content format.
    Gemini uses 'user' / 'model' roles (not 'assistant').
    """
    return [
        types.Content(
            role="user" if msg.role == Role.USER else "model",
            parts=[types.Part.from_text(text=msg.content)],
        )
        for msg in session.messages
    ]


async def _stream_sentences(
    system_prompt: str,
    contents: list[types.Content],
) -> AsyncGenerator[str, None]:
    chunks = await asyncio.to_thread(_fetch_stream, system_prompt, contents)

    buffer = ""
    for chunk in chunks:
        if not chunk.text:
            continue
        buffer += chunk.text
        sentences, buffer = split_sentences(buffer)
        for sentence in sentences:
            yield sentence

    if buffer.strip():
        yield buffer.strip()


def _fetch_stream(
    system_prompt: str,
    contents: list[types.Content],
) -> list:
    return list(
        _client.models.generate_content_stream(
            model=MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
            ),
        )
    )
