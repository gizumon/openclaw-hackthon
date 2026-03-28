"""
LLM response generation using Claude API with streaming.
Reference: https://docs.anthropic.com/en/api/
"""
import logging
from collections.abc import AsyncGenerator

from anthropic import Anthropic

from ..config import config
from ..models.conversation import CallSession, to_api_messages

logger = logging.getLogger(__name__)

_client = Anthropic(api_key=config.ANTHROPIC_API_KEY)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024

# Sentence boundary characters (Japanese + English)
_SENTENCE_ENDS = frozenset("。！？.!?\n")


async def generate_response(session: CallSession) -> AsyncGenerator[str, None]:
    """
    Stream Claude response, yielding sentence-level chunks for TTS.
    Each yielded string is a complete sentence suitable for synthesis.
    """
    messages = to_api_messages(session)

    try:
        async for sentence in _stream_sentences(session.system_prompt, messages):
            yield sentence
    except Exception as e:
        logger.error(f"LLM error: {e}")
        yield "申し訳ありません、エラーが発生しました。"


async def _stream_sentences(
    system_prompt: str, messages: list[dict]
) -> AsyncGenerator[str, None]:
    import asyncio

    buffer = ""

    def _stream_sync():
        with _client.messages.stream(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=system_prompt,
            messages=messages,
        ) as stream:
            return list(stream.text_stream)

    tokens = await asyncio.to_thread(_stream_sync)

    for token in tokens:
        buffer += token
        idx = _last_sentence_boundary(buffer)
        if idx != -1:
            sentence = buffer[: idx + 1].strip()
            buffer = buffer[idx + 1 :]
            if sentence:
                yield sentence

    if buffer.strip():
        yield buffer.strip()


def _last_sentence_boundary(text: str) -> int:
    for i, ch in enumerate(text):
        if ch in _SENTENCE_ENDS:
            return i
    return -1
