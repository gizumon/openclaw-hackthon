"""
LLM provider factory.
Selects the active provider based on LLM_PROVIDER env var.

Supported values:
  gemini     - Google Gemini API (default)
  anthropic  - Anthropic Claude API
"""
import logging
from collections.abc import AsyncGenerator

from ..config import config
from ..models.conversation import CallSession

logger = logging.getLogger(__name__)

_SUPPORTED = ("gemini", "anthropic")


def _load_provider():
    provider = config.LLM_PROVIDER
    if provider == "anthropic":
        from .providers.anthropic_provider import generate_response
        logger.info("LLM provider: Anthropic Claude")
    elif provider == "gemini":
        from .providers.gemini_provider import generate_response
        logger.info("LLM provider: Google Gemini")
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER={provider!r}. Must be one of {_SUPPORTED}"
        )
    return generate_response


# Loaded once at import time
_generate_response_fn = _load_provider()


async def generate_response(session: CallSession) -> AsyncGenerator[str, None]:
    """Route to the configured LLM provider."""
    async for sentence in _generate_response_fn(session):
        yield sentence
