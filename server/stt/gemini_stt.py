"""
Speech-to-Text using Gemini API audio understanding.
Reference: https://ai.google.dev/gemini-api/docs/audio?hl=ja

Approach: buffer audio during speech, transcribe on silence detection.
"""
import asyncio
import base64
import logging

from google import genai
from google.genai import types

from ..audio.converter import mulaw_to_gemini_pcm, pcm16_to_wav
from ..config import config

logger = logging.getLogger(__name__)

_client = genai.Client(api_key=config.GOOGLE_API_KEY)

STT_MODEL = "gemini-2.5-flash"
TRANSCRIPTION_PROMPT = (
    "この音声を文字起こしてください。"
    "音声の内容のみを返してください。無音の場合は空文字を返してください。"
)


async def transcribe_audio(mulaw_chunks: list[bytes]) -> str:
    """
    Transcribe a list of mulaw 8kHz audio chunks.
    Converts to PCM16 16kHz WAV before sending to Gemini.
    Returns empty string if transcription fails or audio is silent.
    """
    if not mulaw_chunks:
        return ""

    pcm_bytes = b"".join(mulaw_to_gemini_pcm(chunk) for chunk in mulaw_chunks)
    wav_bytes = pcm16_to_wav(pcm_bytes)

    try:
        response = await asyncio.to_thread(_transcribe_sync, wav_bytes)
        text = response.text.strip()
        logger.info(f"STT result: {text!r}")
        return text
    except Exception as e:
        logger.error(f"STT error: {e}")
        return ""


def _transcribe_sync(wav_bytes: bytes):
    return _client.models.generate_content(
        model=STT_MODEL,
        contents=[
            types.Content(
                parts=[
                    types.Part.from_text(text=TRANSCRIPTION_PROMPT),
                    types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                ]
            )
        ],
    )
