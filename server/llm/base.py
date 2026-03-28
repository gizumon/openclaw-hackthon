"""
LLM provider interface.
All providers must implement generate_response().
"""
from collections.abc import AsyncGenerator
from typing import Protocol

from ..models.conversation import CallSession

# Sentence boundary characters (Japanese + English)
SENTENCE_ENDS = frozenset("。！？.!?\n")


class LLMProvider(Protocol):
    async def generate_response(
        self, session: CallSession
    ) -> AsyncGenerator[str, None]: ...


def split_sentences(buffer: str) -> tuple[list[str], str]:
    """
    Extract complete sentences from buffer.
    Returns (sentences, remaining_buffer).
    """
    sentences: list[str] = []
    while True:
        idx = next(
            (i for i, ch in enumerate(buffer) if ch in SENTENCE_ENDS), -1
        )
        if idx == -1:
            break
        sentence = buffer[: idx + 1].strip()
        buffer = buffer[idx + 1 :]
        if sentence:
            sentences.append(sentence)
    return sentences, buffer
