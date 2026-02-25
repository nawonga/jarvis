"""SQLite schema for Jarvis storage."""

COMMAND_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS command_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_utc TEXT NOT NULL,
  user TEXT NOT NULL,
  text TEXT NOT NULL,
  intent TEXT NOT NULL,
  domain TEXT NOT NULL,
  status TEXT NOT NULL,
  result_summary TEXT
);
"""

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_command_logs_ts ON command_logs(ts_utc);",
]

ALL_SCHEMAS = [COMMAND_LOG_SCHEMA]
