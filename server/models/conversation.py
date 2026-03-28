from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True)
class CallSession:
    call_sid: str
    stream_sid: str
    system_prompt: str
    messages: tuple[Message, ...]
    is_ai_speaking: bool


def create_session(call_sid: str, stream_sid: str, system_prompt: str) -> CallSession:
    return CallSession(
        call_sid=call_sid,
        stream_sid=stream_sid,
        system_prompt=system_prompt,
        messages=(),
        is_ai_speaking=False,
    )


def add_message(session: CallSession, role: Role, content: str) -> CallSession:
    msg = Message(role=role, content=content)
    return CallSession(
        call_sid=session.call_sid,
        stream_sid=session.stream_sid,
        system_prompt=session.system_prompt,
        messages=session.messages + (msg,),
        is_ai_speaking=session.is_ai_speaking,
    )


def set_ai_speaking(session: CallSession, speaking: bool) -> CallSession:
    return CallSession(
        call_sid=session.call_sid,
        stream_sid=session.stream_sid,
        system_prompt=session.system_prompt,
        messages=session.messages,
        is_ai_speaking=speaking,
    )


def to_api_messages(session: CallSession) -> list[dict]:
    return [
        {"role": msg.role.value, "content": msg.content}
        for msg in session.messages
    ]
