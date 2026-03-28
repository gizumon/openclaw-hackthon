"""
Twilio Media Streams WebSocket handler.

Flow per turn:
  1. Buffer inbound mulaw audio chunks
  2. VAD: detect 500ms of silence after speech
  3. Transcribe buffered audio via Gemini STT
  4. Generate response via LLM provider (streaming, sentence-level)
  5. Synthesize each sentence via Gemini TTS
  6. Send mulaw audio back to Twilio
"""
import asyncio
import base64
import json
import logging

from fastapi import WebSocket

from .audio.converter import compute_rms
from .call_handler import append_transcript, pop_system_prompt, set_call_status
from .llm.factory import generate_response
from .models.conversation import (
    CallSession,
    Role,
    add_message,
    create_session,
    set_ai_speaking,
)
from .stt.gemini_stt import transcribe_audio
from .tts.gemini_tts import synthesize_speech

logger = logging.getLogger(__name__)

# VAD parameters
_SILENCE_THRESHOLD = 400       # RMS below this → silence
_SILENCE_CHUNKS_REQUIRED = 25  # ~500ms at 20ms/chunk (Twilio default)


async def handle_media_stream(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()

    session: CallSession | None = None
    audio_buffer: list[bytes] = []
    silence_count = 0
    has_speech = False

    try:
        async for raw in websocket.iter_text():
            msg = json.loads(raw)
            event = msg.get("event")

            if event == "start":
                session = _on_start(msg, session_id)

            elif event == "media":
                if session is None or session.is_ai_speaking:
                    continue
                chunk = base64.b64decode(msg["media"]["payload"])
                audio_buffer, silence_count, has_speech, session = await _on_media(
                    websocket, session,
                    audio_buffer, silence_count, has_speech, chunk,
                )

            elif event == "stop":
                if session:
                    set_call_status(session.call_sid, "completed")
                break

    except Exception as e:
        logger.error(f"Media stream error: {e}")
    finally:
        logger.info(f"Media stream closed: session_id={session_id}")


def _on_start(msg: dict, session_id: str) -> CallSession:
    start = msg["start"]
    call_sid = start["callSid"]
    stream_sid = start["streamSid"]
    system_prompt = pop_system_prompt(session_id)
    set_call_status(call_sid, "in-progress")
    logger.info(f"Stream started: call_sid={call_sid}")
    return create_session(call_sid, stream_sid, system_prompt)


async def _on_media(
    websocket: WebSocket,
    session: CallSession,
    audio_buffer: list[bytes],
    silence_count: int,
    has_speech: bool,
    chunk: bytes,
) -> tuple[list[bytes], int, bool, CallSession]:
    rms = compute_rms(chunk)

    if rms > _SILENCE_THRESHOLD:
        return audio_buffer + [chunk], 0, True, session

    if not has_speech:
        return audio_buffer, 0, False, session

    audio_buffer = audio_buffer + [chunk]
    silence_count += 1

    if silence_count < _SILENCE_CHUNKS_REQUIRED:
        return audio_buffer, silence_count, has_speech, session

    # Silence threshold reached → process buffered speech
    session = await _process_turn(websocket, session, audio_buffer)
    return [], 0, False, session


async def _process_turn(
    websocket: WebSocket,
    session: CallSession,
    audio_buffer: list[bytes],
) -> CallSession:
    transcript = await transcribe_audio(audio_buffer)
    if not transcript:
        return session

    logger.info(f"User: {transcript}")
    session = add_message(session, Role.USER, transcript)
    append_transcript(session.call_sid, "user", transcript)
    session = set_ai_speaking(session, True)

    full_response = ""
    async for sentence in generate_response(session):
        full_response += sentence
        audio = await synthesize_speech(sentence)
        if audio:
            await _send_audio(websocket, session.stream_sid, audio)

    logger.info(f"Assistant: {full_response}")
    session = add_message(session, Role.ASSISTANT, full_response)
    append_transcript(session.call_sid, "assistant", full_response)
    return set_ai_speaking(session, False)


async def _send_audio(websocket: WebSocket, stream_sid: str, mulaw: bytes) -> None:
    await websocket.send_text(json.dumps({
        "event": "media",
        "streamSid": stream_sid,
        "media": {"payload": base64.b64encode(mulaw).decode()},
    }))
