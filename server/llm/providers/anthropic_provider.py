"""
LLM provider: Anthropic Claude API
Reference: https://docs.anthropic.com/en/api/
"""
import asyncio
import logging
from collections.abc import AsyncGenerator

from anthropic import Anthropic

from ...config import config
from ...models.conversation import CallSession, to_api_messages
from ..base import split_sentences

logger = logging.getLogger(__name__)

_client = Anthropic(api_key=config.ANTHROPIC_API_KEY)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024


async def generate_response(session: CallSession) -> AsyncGenerator[str, None]:
    """Stream Claude response, yielding sentence-level chunks for TTS."""
    messages = to_api_messages(session)

    try:
        async for sentence in _stream_sentences(session.system_prompt, messages):
            yield sentence
    except Exception as e:
        logger.error(f"Claude LLM error: {e}")
        yield "申し訳ありません、エラーが発生しました。"


async def _stream_sentences(
    system_prompt: str,
    messages: list[dict],
) -> AsyncGenerator[str, None]:
    tokens = await asyncio.to_thread(_fetch_stream, system_prompt, messages)

    buffer = ""
    for token in tokens:
        buffer += token
        sentences, buffer = split_sentences(buffer)
        for sentence in sentences:
            yield sentence

    if buffer.strip():
        yield buffer.strip()


def _fetch_stream(system_prompt: str, messages: list[dict]) -> list[str]:
    with _client.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=messages,
    ) as stream:
        return list(stream.text_stream)
