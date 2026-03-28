"""
Twilio call management: outbound dialing and TwiML generation.
Reference: https://www.twilio.com/docs/voice/media-streams
"""
import logging
import uuid

from twilio.rest import Client
from twilio.twiml.voice_response import Connect, Stream, VoiceResponse

from .config import config

logger = logging.getLogger(__name__)

_twilio = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)

# session_id → system_prompt (consumed once when TwiML is fetched)
_pending: dict[str, str] = {}

# call_sid → session status and transcript
_calls: dict[str, dict] = {}


def initiate_say_call(to: str, message: str) -> str:
    """
    Start an outbound call that speaks a fixed message using <Say>.
    Returns call_sid.
    """
    twiml = (
        '<Response>'
        f'<Say language="ja-JP" voice="Polly.Mizuki">{message}</Say>'
        '</Response>'
    )
    call = _twilio.calls.create(
        to=to,
        from_=config.TWILIO_PHONE_NUMBER,
        twiml=twiml,
    )
    _calls[call.sid] = {"status": "queued", "messages": []}
    logger.info(f"Say call initiated: sid={call.sid} to={to}")
    return call.sid


def initiate_call(to: str, system_prompt: str) -> tuple[str, str]:
    """
    Start an outbound call via Twilio.
    Returns (call_sid, session_id).
    """
    session_id = str(uuid.uuid4())
    _pending[session_id] = system_prompt

    call = _twilio.calls.create(
        to=to,
        from_=config.TWILIO_PHONE_NUMBER,
        url=f"{config.SERVER_URL}/twiml/{session_id}",
    )
    _calls[call.sid] = {"status": "queued", "messages": []}
    logger.info(f"Outbound call initiated: sid={call.sid} to={to}")
    return call.sid, session_id


def build_twiml(session_id: str) -> str:
    """Return TwiML that connects Twilio to our media stream WebSocket."""
    response = VoiceResponse()
    connect = Connect()
    ws_url = config.SERVER_URL.replace("https://", "wss://").replace("http://", "ws://")
    stream = Stream(url=f"{ws_url}/media-stream/{session_id}")
    connect.append(stream)
    response.append(connect)
    return str(response)


def pop_system_prompt(session_id: str) -> str:
    return _pending.pop(session_id, "あなたは役立つアシスタントです。")


def get_call_info(call_sid: str) -> dict | None:
    return _calls.get(call_sid)


def append_transcript(call_sid: str, role: str, content: str) -> None:
    if call_sid in _calls:
        _calls[call_sid]["messages"].append({"role": role, "content": content})


def set_call_status(call_sid: str, status: str) -> None:
    if call_sid in _calls:
        _calls[call_sid]["status"] = status
