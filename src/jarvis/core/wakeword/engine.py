"""Wake word engine wrapper.

Provider: Picovoice Porcupine
AccessKey: env var PV_ACCESS_KEY
Keyword model: .ppn file under config/wakeword/
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class WakewordConfig:
    keyword_path: Path
    # Porcupine language model. Must match the keyword language.
    # For Korean keywords (.ppn), use porcupine_params_ko.pv
    model_path: Optional[Path] = None
    sensitivity: float = 0.6
    # Audio input device index for pvrecorder. If None, use default.
    device_index: int | None = None


class WakewordEngine:
    """Abstract-ish wrapper for wake word detection."""

    def __init__(self, cfg: WakewordConfig):
        self.cfg = cfg
        self._porcupine = None
        self._pa = None
        self._stream = None

    def start(self) -> None:
        try:
            import pvporcupine  # type: ignore
            from pvrecorder import PvRecorder  # type: ignore
        except Exception as e:
            raise RuntimeError(
                "Missing dependencies for Porcupine wakeword. Install: pip install pvporcupine pvrecorder"
            ) from e

        access_key = os.environ.get("PV_ACCESS_KEY")
        if not access_key:
            raise RuntimeError("PV_ACCESS_KEY environment variable is required for Porcupine")

        if not self.cfg.keyword_path.exists():
            raise FileNotFoundError(
                f"Wake word keyword file not found: {self.cfg.keyword_path} (put your .ppn there)"
            )

        self._porcupine = pvporcupine.create(
            access_key=access_key,
            model_path=str(self.cfg.model_path) if self.cfg.model_path else None,
            keyword_paths=[str(self.cfg.keyword_path)],
            sensitivities=[float(self.cfg.sensitivity)],
        )

        # Use pvrecorder for microphone capture (more reliable on RPi/PipeWire than PyAudio defaults)
        device_index = self.cfg.device_index if self.cfg.device_index is not None else -1
        self._stream = PvRecorder(
            frame_length=self._porcupine.frame_length,
            device_index=int(device_index),
        )
        self._stream.start()

    def wait_for_wake(self) -> None:
        if not self._porcupine or not self._stream:
            raise RuntimeError("WakewordEngine not started")

        # NOTE: We intentionally do NOT stop the stream here.
        # The application should keep the wakeword stream alive across turns
        # for reliability, and stop it only on shutdown.
        while True:
            frame = self._stream.read()
            keyword_index = self._porcupine.process(frame)
            if keyword_index >= 0:
                return

    def stop(self) -> None:
        # Be defensive: stop/delete can occasionally throw while ALSA device
        # is transitioning. We still want best-effort release of resources.
        try:
            if self._stream:
                try:
                    self._stream.stop()
                except Exception:
                    pass
                try:
                    self._stream.delete()
                except Exception:
                    pass
            if self._porcupine:
                try:
                    self._porcupine.delete()
                except Exception:
                    pass
        finally:
            self._stream = None
            self._porcupine = None
