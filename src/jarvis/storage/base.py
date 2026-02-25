"""Storage interface for Jarvis.

This prevents hard-coupling to SQLite.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CommandLog:
    ts_utc: str
    user: str
    text: str
    intent: str
    domain: str
    status: str
    result_summary: str | None = None


class Storage(Protocol):
    def init_db(self) -> None: ...

    def save_command_log(self, log: CommandLog) -> int: ...
