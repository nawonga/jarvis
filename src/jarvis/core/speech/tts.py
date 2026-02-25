"""Text-to-speech (local-first).

Providers:
- Piper (local neural TTS) - may not have stable Korean voices.
- eSpeak-ng (bundled) - lower quality, but reliable + fully offline.

We keep eSpeak as a safe fallback so the assistant always speaks.
"""

from __future__ import annotations

import subprocess
import time
import shutil
from dataclasses import dataclass
from pathlib import Path


class TtsError(RuntimeError):
    pass


@dataclass(frozen=True)
class PiperTtsConfig:
    piper_bin: Path
    model_path: Path
    config_path: Path
    speaker: int | None = None
    output_device: str | None = None
    debug: bool = False


@dataclass(frozen=True)
class EspeakTtsConfig:
    espeak_bin: Path
    voice: str = "ko"
    speed: int = 140
    output_device: str | None = None
    debug: bool = False


class PiperTtsEngine:
    def __init__(self, cfg: PiperTtsConfig):
        self.cfg = cfg

    def speak(self, text: str) -> None:
        if not self.cfg.piper_bin.exists():
            raise FileNotFoundError(f"Piper binary not found: {self.cfg.piper_bin}")
        if not self.cfg.model_path.exists():
            raise FileNotFoundError(f"Piper model not found: {self.cfg.model_path}")
        if not self.cfg.config_path.exists():
            raise FileNotFoundError(f"Piper config not found: {self.cfg.config_path}")

        import tempfile

        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "tts.wav"
            piper_cmd = [
                str(self.cfg.piper_bin),
                "--model",
                str(self.cfg.model_path),
                "--config",
                str(self.cfg.config_path),
                "--output_file",
                str(out_wav),
            ]
            if self.cfg.speaker is not None:
                piper_cmd += ["--speaker", str(int(self.cfg.speaker))]
            if self.cfg.debug:
                piper_cmd.append("--debug")

            subprocess.run(piper_cmd, input=text.encode("utf-8"), check=True)

            _play_wav(out_wav, output_device=self.cfg.output_device)


class EspeakTtsEngine:
    def __init__(self, cfg: EspeakTtsConfig):
        self.cfg = cfg

    def speak(self, text: str) -> None:
        if not self.cfg.espeak_bin.exists():
            raise FileNotFoundError(f"eSpeak-ng binary not found: {self.cfg.espeak_bin}")

        import tempfile

        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "tts.wav"
            cmd = [
                str(self.cfg.espeak_bin),
                "-v",
                self.cfg.voice,
                "-s",
                str(int(self.cfg.speed)),
                "-w",
                str(out_wav),
                "--stdin",
            ]
            subprocess.run(cmd, input=text.encode("utf-8"), check=True)

            _play_wav(out_wav, output_device=self.cfg.output_device)


def _play_wav(wav_path: Path, output_device: str | None) -> None:
    """Play wav with best-effort fallbacks.

    PipeWire can keep raw hw/plughw devices busy; if a device fails,
    retry with `default`.
    """

    candidates: list[list[str]] = []

    # Prefer PipeWire-native playback when available.
    # This avoids ALSA "Device or resource busy" in PipeWire-managed systems.
    if shutil.which("pw-play"):
        candidates.append(["pw-play", str(wav_path)])
    if shutil.which("paplay"):
        candidates.append(["paplay", str(wav_path)])

    # ALSA fallback.
    if output_device:
        candidates.append(["aplay", "-D", output_device, str(wav_path)])
    candidates.append(["aplay", "-D", "default", str(wav_path)])
    candidates.append(["aplay", str(wav_path)])

    last_err: Exception | None = None
    for cmd in candidates:
        try:
            subprocess.run(cmd, check=True)
            return
        except Exception as e:
            last_err = e
            # small backoff to allow device to be released
            time.sleep(0.1)
            continue

    raise TtsError(f"Failed to play wav via aplay: {wav_path}") from last_err


class TtsEngine:
    """Facade engine that can use a primary provider and optionally a fallback."""

    def __init__(
        self,
        primary: PiperTtsEngine | EspeakTtsEngine,
        fallback: PiperTtsEngine | EspeakTtsEngine | None = None,
    ):
        self.primary = primary
        self.fallback = fallback

    def speak(self, text: str) -> None:
        try:
            self.primary.speak(text)
        except Exception as e:
            if not self.fallback:
                raise
            # If primary fails (or produces unacceptable results), we at least speak something.
            try:
                self.fallback.speak(text)
            except Exception:
                raise TtsError("Both primary and fallback TTS failed") from e
