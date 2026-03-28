"""
OpenClaw Voice Server
FastAPI application exposing endpoints for Twilio integration.

Endpoints:
  GET  /health                   - Health check
  POST /calls                    - Initiate outbound voice call
  GET  /twiml/{session_id}       - TwiML for Twilio callback
  WS   /media-stream/{session_id} - Twilio Media Streams WebSocket
  GET  /calls/{call_sid}/status   - Call status
  GET  /calls/{call_sid}/transcript - Conversation transcript
"""
import logging

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import Response
from pydantic import BaseModel

from .call_handler import build_twiml, get_call_info, initiate_call, initiate_say_call
from .config import config
from .media_stream import handle_media_stream

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(title="OpenClaw Voice Server", version="1.0.0")


class CallRequest(BaseModel):
    to: str
    system_prompt: str = "あなたは役立つアシスタントです。簡潔に日本語で話してください。"


class SayCallRequest(BaseModel):
    to: str
    message: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/calls/say")
def create_say_call(body: SayCallRequest):
    """Initiate an outbound call that speaks a fixed message in Japanese."""
    to = config.DEMO_PHONE_NUMBER or body.to
    call_sid = initiate_say_call(to=to, message=body.message)
    demo = bool(config.DEMO_PHONE_NUMBER)
    return {"call_sid": call_sid, "status": "queued", "demo": demo, "to": to}


@app.post("/calls")
def create_call(body: CallRequest):
    """Initiate an outbound voice call via Twilio.
    If DEMO_PHONE_NUMBER is set, the destination is fixed to that number.
    """
    to = config.DEMO_PHONE_NUMBER or body.to
    call_sid, session_id = initiate_call(
        to=to,
        system_prompt=body.system_prompt,
    )
    demo = bool(config.DEMO_PHONE_NUMBER)
    return {"call_sid": call_sid, "session_id": session_id, "status": "queued", "demo": demo, "to": to}


@app.api_route("/twiml/{session_id}", methods=["GET", "POST"])
def get_twiml(session_id: str):
    """Return TwiML that connects Twilio to our media stream."""
    twiml = build_twiml(session_id)
    return Response(content=twiml, media_type="application/xml")


@app.websocket("/media-stream/{session_id}")
async def media_stream(websocket: WebSocket, session_id: str):
    """Twilio Media Streams WebSocket endpoint."""
    await handle_media_stream(websocket, session_id)


@app.get("/calls/{call_sid}/status")
def get_call_status(call_sid: str):
    call = get_call_info(call_sid)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    return {"call_sid": call_sid, "status": call["status"]}


@app.get("/calls/{call_sid}/transcript")
def get_transcript(call_sid: str):
    call = get_call_info(call_sid)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    return {"call_sid": call_sid, "messages": call["messages"]}
