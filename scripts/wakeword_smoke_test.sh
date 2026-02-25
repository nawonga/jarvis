#!/usr/bin/env bash
set -euo pipefail

# Wakeword smoke test:
# - waits for wake word using Porcupine
# - plays TTS response when detected
#
# Usage:
#   export PV_ACCESS_KEY=...
#   ./scripts/wakeword_smoke_test.sh

cd "$(dirname "$0")/.."

source .venv/bin/activate

PYTHONPATH=src python - <<"PY"
import os

from jarvis.config.loader import load_settings
from jarvis.config.secrets import load_secrets
from jarvis.core.wakeword.engine import WakewordConfig, WakewordEngine
from jarvis.core.speech.tts import (
    EspeakTtsConfig,
    EspeakTtsEngine,
    PiperTtsConfig,
    PiperTtsEngine,
    TtsEngine,
)

load_secrets()
settings = load_settings()

if not os.environ.get("PV_ACCESS_KEY"):
    raise RuntimeError(
        "PV_ACCESS_KEY environment variable is required. "
        "Example: export PV_ACCESS_KEY=..."
    )

wake = WakewordEngine(
    WakewordConfig(
        keyword_path=settings.wakeword_engine.keyword_path,
        model_path=settings.wakeword_engine.model_path,
        device_index=settings.wakeword_engine.device_index,
        sensitivity=settings.wakeword_engine.sensitivity,
    )
)

piper_engine = PiperTtsEngine(
    PiperTtsConfig(
        piper_bin=settings.paths.project_root / "bin" / "piper",
        model_path=settings.tts_engine.model_path,
        config_path=settings.tts_engine.config_path,
        speaker=None,
        output_device=settings.audio.output_device,
        debug=False,
    )
)
espeak_engine = EspeakTtsEngine(
    EspeakTtsConfig(
        espeak_bin=settings.tts_engine.espeak_bin,
        voice=settings.tts_engine.espeak_voice,
        speed=settings.tts_engine.espeak_speed,
        output_device=settings.audio.output_device,
        debug=False,
    )
)

if settings.tts_engine.provider.lower() == "piper":
    tts = TtsEngine(primary=piper_engine, fallback=espeak_engine)
else:
    tts = TtsEngine(primary=espeak_engine, fallback=piper_engine)

print(f"[wakeword_smoke_test] waiting for wake word: {settings.assistant.wake_word}")
wake.start()
try:
    wake.wait_for_wake()
    print("[wakeword_smoke_test] detected!")
    tts.speak(settings.assistant.wake_response)
finally:
    wake.stop()
PY
