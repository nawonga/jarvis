"""Speech-to-text (local) via faster-whisper.

This is MVP-level scaffolding.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile
import wave
import time
import math


@dataclass(frozen=True)
class SttConfig:
    model_size: str = "small"
    device: str = "cpu"
    compute_type: str = "int8"
    language: str = "ko"
    beam_size: int = 1


class SttEngine:
    def __init__(self, cfg: SttConfig):
        self.cfg = cfg
        self._model = None

    def start(self) -> None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as e:
            raise RuntimeError(
                "Missing faster-whisper. Install: pip install faster-whisper"
            ) from e

        self._model = WhisperModel(
            self.cfg.model_size,
            device=self.cfg.device,
            compute_type=self.cfg.compute_type,
        )

    def transcribe_wav(self, wav_path: Path) -> str:
        if not self._model:
            raise RuntimeError("SttEngine not started")
        segments, info = self._model.transcribe(
            str(wav_path),
            language=self.cfg.language,
            beam_size=int(self.cfg.beam_size),
            vad_filter=True,
        )
        text = "".join(seg.text for seg in segments).strip()
        return text


def record_wav(
    output_path: Path,
    seconds: int = 5,
    device: str | None = None,
    rate: int = 16000,
) -> None:
    """Record a mono WAV using ALSA arecord.

    This keeps the MVP lightweight and avoids binding to a Python audio stack.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "arecord",
        "-q",  # quiet
        "-d",
        str(seconds),
        "-c",
        "1",
        "-r",
        str(rate),
        "-f",
        "S16_LE",
        "-t",
        "wav",
    ]
    if device:
        cmd += ["-D", device]
    cmd.append(str(output_path))

    subprocess.run(cmd, check=True)


def record_wav_vad(
    output_path: Path,
    *,
    device: str | None = None,
    rate: int = 16000,
    max_seconds: float = 8.0,
    start_threshold_rms: int = 250,
    end_silence_seconds: float = 0.8,
    min_record_seconds: float = 0.4,
) -> None:
    """Record a mono WAV using a simple energy-based VAD.

    Implementation notes:
    - Uses `arecord` streaming to stdout (raw S16_LE PCM).
    - Starts when RMS energy crosses `start_threshold_rms`.
    - Stops when silence has lasted `end_silence_seconds` after speech started.

    This avoids adding new Python audio dependencies.
    """

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 20ms frames
    frame_ms = 20
    frame_samples = int(rate * frame_ms / 1000)
    frame_bytes = frame_samples * 2  # S16_LE

    cmd = [
        "arecord",
        "-q",
        "-c",
        "1",
        "-r",
        str(rate),
        "-f",
        "S16_LE",
        "-t",
        "raw",
    ]
    if device:
        cmd += ["-D", device]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None

    started = False
    started_ts: float | None = None
    silence_since_ts: float | None = None
    raw_audio = bytearray()
    deadline = time.time() + max_seconds

    try:
        while time.time() < deadline:
            chunk = proc.stdout.read(frame_bytes)
            if not chunk or len(chunk) < frame_bytes:
                break

            # Compute RMS for S16_LE without audioop (removed in Python 3.13).
            # Interpret bytes as little-endian signed 16-bit samples.
            acc = 0
            n = 0
            mv = memoryview(chunk)
            for i in range(0, len(mv) - 1, 2):
                s = int.from_bytes(mv[i : i + 2], byteorder="little", signed=True)
                acc += s * s
                n += 1
            rms = int(math.sqrt(acc / n)) if n else 0

            if not started:
                if rms >= start_threshold_rms:
                    started = True
                    started_ts = time.time()
                    raw_audio.extend(chunk)
                    silence_since_ts = None
                continue

            # started
            raw_audio.extend(chunk)

            if rms < start_threshold_rms:
                silence_since_ts = silence_since_ts or time.time()
            else:
                silence_since_ts = None

            if started_ts is None:
                started_ts = time.time()

            recorded_for = time.time() - started_ts
            if recorded_for < min_record_seconds:
                continue

            if silence_since_ts and (time.time() - silence_since_ts) >= end_silence_seconds:
                break
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=1)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    # Write WAV
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(raw_audio))
