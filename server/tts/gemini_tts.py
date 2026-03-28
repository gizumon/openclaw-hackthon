"""
Text-to-Speech using Gemini TTS via Google Gen AI SDK.
Reference: https://docs.cloud.google.com/text-to-speech/docs/gemini-tts?hl=ja

Output is converted to mulaw 8kHz for direct use with Twilio.

⚠️ Verify before use:
  - TTS_MODEL: confirm model ID in Google AI Studio
  - VOICE_NAME: confirm available Japanese voice names
  - GEMINI_TTS_RATE in converter.py: confirm actual output sample rate
"""
import asyncio
import logging

from google import genai
from google.genai import types

from ..audio.converter import gemini_tts_to_mulaw
from ..config import config

logger = logging.getLogger(__name__)

_client = genai.Client(api_key=config.GOOGLE_API_KEY)

# ⚠️ Verify model ID from: https://docs.cloud.google.com/text-to-speech/docs/gemini-tts
TTS_MODEL = "gemini-2.5-flash-preview-tts"

# ⚠️ Verify Japanese voice name from Google AI Studio or Cloud Console
# Other candidates: "Charon", "Fenrir", "Aoede"
VOICE_NAME = "Kore"


async def synthesize_speech(text: str) -> bytes:
    """
    Convert text to speech using Gemini TTS.
    Returns mulaw 8kHz bytes ready for Twilio, or empty bytes on error.
    """
    if not text.strip():
        return b""

    try:
        pcm_bytes = await asyncio.to_thread(_synthesize_sync, text)
        return gemini_tts_to_mulaw(pcm_bytes)
    except Exception as e:
        logger.error(f"TTS error: {e}")
        return b""


def _synthesize_sync(text: str) -> bytes:
    response = _client.models.generate_content(
        model=TTS_MODEL,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=VOICE_NAME,
                    )
                )
            ),
        ),
    )
    # inline_data.data is already raw PCM bytes (not base64)
    pcm = response.candidates[0].content.parts[0].inline_data.data
    # audioop requires even-length PCM16 (2 bytes/sample) — trim odd byte if needed
    if len(pcm) % 2 != 0:
        pcm = pcm[:-1]
    return pcm
