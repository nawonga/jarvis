from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path('/home/node/.openclaw/workspace/data/llm_usage.db')
SCHEMA_PATH = Path('/home/node/.openclaw/workspace/bin/llm_usage_schema.sql')


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    if SCHEMA_PATH.exists():
        conn.executescript(SCHEMA_PATH.read_text(encoding='utf-8'))
    return conn


def log_llm_request(*, system: str, provider: str, model: str, success: bool, error_code: str | None = None, stop_reason: str | None = None, latency_ms: int | None = None, surface: str | None = None, session_key: str | None = None, raw: dict | None = None, input_tokens: int | None = None, output_tokens: int | None = None, cache_read_tokens: int | None = None, cache_write_tokens: int | None = None, total_tokens: int | None = None, input_cost: float | None = None, output_cost: float | None = None, cache_read_cost: float | None = None, cache_write_cost: float | None = None, total_cost: float | None = None) -> None:
    conn = _conn()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO llm_requests (ts, system, provider, model, surface, session_key, success, error_code, stop_reason, latency_ms, raw_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            datetime.now(timezone.utc).isoformat(),
            system,
            provider,
            model,
            surface,
            session_key,
            1 if success else 0,
            error_code,
            stop_reason,
            latency_ms,
            json.dumps(raw, ensure_ascii=False) if raw is not None else None,
        ),
    )
    req_id = cur.lastrowid
    cur.execute(
        'INSERT OR REPLACE INTO llm_usage (request_id, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, total_tokens, input_cost, output_cost, cache_read_cost, cache_write_cost, total_cost) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (req_id, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, total_tokens, input_cost, output_cost, cache_read_cost, cache_write_cost, total_cost),
    )
    conn.commit()
    conn.close()
