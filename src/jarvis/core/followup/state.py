from dataclasses import dataclass, field
from collections import deque
from typing import Optional
import time

@dataclass
class FollowupItem:
    text: str
    received_at: float
    route_candidate: str | None = None
    request_id: str | None = None
    trace_id: str | None = None

@dataclass
class FollowupState:
    open: bool = False
    phase: str = "closed"   # speaking | post_speaking | closed
    opened_at: float | None = None
    deadline_at: float | None = None
    speech_pause_logged: bool = False
    queue: deque[FollowupItem] = field(default_factory=deque)
