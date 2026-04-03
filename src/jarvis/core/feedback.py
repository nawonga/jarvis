from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

FEEDBACK_WORDS = {
    '잘했어': 'positive',
    '아니야': 'negative',
}

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = PROJECT_ROOT / 'data' / 'cache'
STATE_PATH = CACHE_DIR / 'voice_last_turn.json'
LOG_PATH = CACHE_DIR / 'voice_feedback.jsonl'


def is_feedback_text(text: str) -> bool:
    return (text or '').strip() in FEEDBACK_WORDS


def remember_turn(*, utterance: str, route: str, note: str | None = None) -> None:
    return None


def record_feedback(text: str) -> str:
    kind = FEEDBACK_WORDS.get((text or '').strip())
    return kind or 'ignored'
