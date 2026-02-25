#!/usr/bin/env bash
set -euo pipefail

# Gemini smoke test (Google AI Studio / Gemini Developer API)

cd "$(dirname "$0")/.."
source .venv/bin/activate

PYTHONPATH=src python - <<"PY"
from jarvis.config.secrets import load_secrets
from jarvis.core.llm.gemini_client import GeminiClient, GeminiConfig, DEFAULT_SYSTEM_PROMPT_KO

load_secrets()

client = GeminiClient(GeminiConfig(model="gemini-flash-latest", timeout_seconds=20, max_output_tokens=128))
text = "오늘 날씨가 어때?"
print("Q:", text)
print("A:", client.generate(text, DEFAULT_SYSTEM_PROMPT_KO))
PY
