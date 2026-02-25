#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

TEXT_DEFAULT="안녕하세요. 페퍼입니다. 무엇을 도와드릴까요?"
TEXT="${1:-$TEXT_DEFAULT}"

printf '[tts_smoke_test] text: %s\n' "$TEXT"
echo "[tts_smoke_test] provider from config/settings.yaml will be used"

export PYTHONIOENCODING=UTF-8

# Pass the text as argv[1] to python. The "-" means "script from stdin".
python - "$TEXT" <<'PY'
from jarvis.config.loader import load_settings
from jarvis.core.speech.tts import (
    EspeakTtsConfig,
    EspeakTtsEngine,
    PiperTtsConfig,
    PiperTtsEngine,
    TtsEngine,
)

s = load_settings()

piper = PiperTtsEngine(
    PiperTtsConfig(
        piper_bin=s.paths.project_root / "bin" / "piper",
        model_path=s.tts_engine.model_path,
        config_path=s.tts_engine.config_path,
        speaker=None,
        output_device=s.audio.output_device,
        debug=False,
    )
)
espeak = EspeakTtsEngine(
    EspeakTtsConfig(
        espeak_bin=s.tts_engine.espeak_bin,
        voice=s.tts_engine.espeak_voice,
        speed=s.tts_engine.espeak_speed,
        output_device=s.audio.output_device,
        debug=False,
    )
)

if s.tts_engine.provider.lower() == "piper":
    tts = TtsEngine(primary=piper, fallback=espeak)
else:
    tts = TtsEngine(primary=espeak, fallback=piper)

import sys
text = sys.argv[1]
tts.speak(text)
PY

echo "[tts_smoke_test] done"
