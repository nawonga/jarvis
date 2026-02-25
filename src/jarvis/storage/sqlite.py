"""SQLite implementation of Jarvis storage."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from .base import CommandLog
from . import models


class SqliteStorage:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def session(self) -> Iterable[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.session() as conn:
            for schema in models.ALL_SCHEMAS:
                conn.execute(schema)
            for index in models.INDEXES:
                conn.execute(index)

    def save_command_log(self, log: CommandLog) -> int:
        with self.session() as conn:
            cur = conn.execute(
                "INSERT INTO command_logs (ts_utc, user, text, intent, domain, status, result_summary) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    log.ts_utc,
                    log.user,
                    log.text,
                    log.intent,
                    log.domain,
                    log.status,
                    log.result_summary,
                ),
            )
            return int(cur.lastrowid)
