"""Normalized message envelope for Jarvis-originated requests."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class MessageContext:
    zone: str
    node_id: str
    audio_origin: str
    session_state: str = "listening"


@dataclass(frozen=True)
class MessagePayload:
    text: str
    user: str
    input_mode: str = "voice"
    context: MessageContext | None = None


@dataclass(frozen=True)
class MessageEnvelope:
    message_id: str
    trace_id: str
    request_id: str
    source: str
    target: str
    type: str
    timestamp: str
    priority: str
    payload: MessagePayload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NodeContext:
    node_id: str
    zone: str
    audio_origin: str


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}"


def build_voice_request(
    *,
    text: str,
    user: str,
    node: NodeContext,
    target: str = "openclaw",
    message_type: str = "request.intent.resolve",
    priority: str = "normal",
    session_state: str = "listening",
    now: datetime | None = None,
) -> MessageEnvelope:
    now = now or datetime.now().astimezone()
    return MessageEnvelope(
        message_id=_new_id("msg"),
        trace_id=_new_id("trace"),
        request_id=_new_id("req"),
        source=node.node_id,
        target=target,
        type=message_type,
        timestamp=now.isoformat(),
        priority=priority,
        payload=MessagePayload(
            text=text,
            user=user,
            input_mode="voice",
            context=MessageContext(
                zone=node.zone,
                node_id=node.node_id,
                audio_origin=node.audio_origin,
                session_state=session_state,
            ),
        ),
    )
