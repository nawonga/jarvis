"""Secrets loader.

We primarily rely on environment variables, but on embedded devices it's
convenient to load secrets from a file as a fallback.

Supported:
- ~/.config/jarvis/secrets.env

File format:
  KEY=VALUE
  export KEY=VALUE   (also supported)
  # comments

We intentionally keep this minimal and dependency-free.
"""

from __future__ import annotations

import os
from pathlib import Path


DEFAULT_SECRETS_FILE = Path("~/.config/jarvis/secrets.env").expanduser()
DEFAULT_GCP_TTS_JSON = Path("~/.config/jarvis/gcp-tts-sa.json").expanduser()


def _parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None

    if line.startswith("export "):
        line = line[len("export ") :].strip()

    if "=" not in line:
        return None

    key, value = line.split("=", 1)
    key = key.strip()
    value = value.strip().strip('"').strip("'")
    if not key:
        return None
    return key, value


def load_secrets(path: Path = DEFAULT_SECRETS_FILE) -> None:
    """Load secrets from file into os.environ if not already present."""
    try:
        if not path.exists():
            return
        for raw in path.read_text(encoding="utf-8").splitlines():
            parsed = _parse_env_line(raw)
            if not parsed:
                continue
            key, value = parsed
            os.environ.setdefault(key, value)
    except Exception:
        # Never crash the app due to secrets parsing.
        return

    # Convenience fallback:
    # If GOOGLE_APPLICATION_CREDENTIALS is not explicitly set but the standard
    # local service-account file exists, bind it automatically.
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") and DEFAULT_GCP_TTS_JSON.exists():
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(DEFAULT_GCP_TTS_JSON)


def ensure_secret(key: str) -> None:
    """Raise a helpful error if a required secret is missing."""
    if os.environ.get(key):
        return
    raise RuntimeError(
        f"Missing required secret: {key}. Add it to {DEFAULT_SECRETS_FILE} as {key}=..."
    )
