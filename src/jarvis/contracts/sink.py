"""Temporary sink for normalized Jarvis messages.

For now we only persist generated envelopes as JSONL for inspection.
Actual downstream delivery will be added later.
"""

from __future__ import annotations

import json
from pathlib import Path

from jarvis.contracts.message import MessageEnvelope


class JsonlMessageSink:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, envelope: MessageEnvelope) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(envelope.to_dict(), ensure_ascii=False) + "\n")
