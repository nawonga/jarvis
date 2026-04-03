"""Speech-to-text (local) via faster-whisper.

This is MVP-level scaffolding.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import subprocess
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


@dataclass(frozen=True)
class GoogleCloudSttConfig:
    language_code: str = "ko-KR"
    sample_rate_hz: int = 16000
    model: str | None = "latest_short"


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


class GoogleCloudSttEngine:
    def __init__(self, cfg: GoogleCloudSttConfig):
        self.cfg = cfg
        self._client = None

    def start(self) -> None:
        try:
            from google.cloud import speech  # type: ignore
        except Exception as e:
            raise RuntimeError(
                "Missing google-cloud-speech. Install: pip install google-cloud-speech"
            ) from e
        self._client = speech.SpeechClient()

    def transcribe_wav(self, wav_path: Path) -> str:
        if self._client is None:
            raise RuntimeError("GoogleCloudSttEngine not started")

        from google.cloud import speech  # type: ignore

        content = wav_path.read_bytes()
        audio = speech.RecognitionAudio(content=content)
        config_kwargs = {
            "encoding": speech.RecognitionConfig.AudioEncoding.LINEAR16,
            "sample_rate_hertz": int(self.cfg.sample_rate_hz),
            "language_code": self.cfg.language_code,
            "enable_automatic_punctuation": True,
        }
        if self.cfg.model:
            config_kwargs["model"] = self.cfg.model
        config = speech.RecognitionConfig(**config_kwargs)

        response = self._client.recognize(config=config, audio=audio)
        texts: list[str] = []
        for result in response.results:
            if result.alternatives:
                texts.append(result.alternatives[0].transcript)
        return " ".join(t.strip() for t in texts if t and t.strip()).strip()

    def transcribe_streaming_pvrecorder(
        self,
        *,
        device_index: int,
        sample_rate_hz: int = 16000,
        max_seconds: float = 6.0,
        start_threshold_rms: int = 180,
        end_silence_seconds: float = 0.4,
        interim_callback: Callable[[str, bool], None] | None = None,
    ) -> str:
        """Low-latency streaming STT using pvrecorder + Google streaming_recognize.

        - Starts sending audio as soon as speech is detected.
        - Stops on end-of-speech silence timeout.
        """
        if self._client is None:
            raise RuntimeError("GoogleCloudSttEngine not started")

        try:
            from google.cloud import speech  # type: ignore
            from pvrecorder import PvRecorder  # type: ignore
        except Exception as e:
            raise RuntimeError("Missing dependencies for streaming STT") from e

        frame_ms = 10
        frame_samples = int(sample_rate_hz * frame_ms / 1000)
        recorder = PvRecorder(frame_length=frame_samples, device_index=int(device_index))

        streaming_config = speech.StreamingRecognitionConfig(
            config=speech.RecognitionConfig(
                encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
                sample_rate_hertz=int(sample_rate_hz),
                language_code=self.cfg.language_code,
                model=self.cfg.model or "latest_short",
                enable_automatic_punctuation=True,
            ),
            interim_results=True,
            single_utterance=True,
        )

        started = False
        silence_since_ts: float | None = None
        sent_chunks = 0
        deadline = time.time() + max_seconds

        def req_iter():
            nonlocal started, silence_since_ts, sent_chunks
            recorder.start()
            try:
                while time.time() < deadline:
                    samples = recorder.read()  # list[int16]
                    if not samples:
                        continue

                    acc = 0
                    n = 0
                    for s in samples:
                        acc += int(s) * int(s)
                        n += 1
                    rms = int(math.sqrt(acc / n)) if n else 0

                    chunk = bytearray()
                    for s in samples:
                        chunk.extend(int(s).to_bytes(2, byteorder="little", signed=True))

                    if not started:
                        if rms >= start_threshold_rms:
                            started = True
                            silence_since_ts = None
                        else:
                            continue

                    sent_chunks += 1
                    yield speech.StreamingRecognizeRequest(audio_content=bytes(chunk))

                    if rms < start_threshold_rms:
                        silence_since_ts = silence_since_ts or time.time()
                    else:
                        silence_since_ts = None

                    if silence_since_ts and (time.time() - silence_since_ts) >= end_silence_seconds:
                        break
            finally:
                try:
                    recorder.stop()
                except Exception:
                    pass
                try:
                    recorder.delete()
                except Exception:
                    pass

        final_parts: list[str] = []
        last_interim = ""
        responses = self._client.streaming_recognize(config=streaming_config, requests=req_iter())
        for response in responses:
            for result in response.results:
                if not result.alternatives:
                    continue
                text = (result.alternatives[0].transcript or "").strip()
                if not text:
                    continue
                if result.is_final:
                    final_parts.append(text)
                    if interim_callback:
                        interim_callback(text, True)
                else:
                    last_interim = text
                    if interim_callback:
                        interim_callback(text, False)

        if sent_chunks == 0:
            raise NoSpeechCapturedError("No audio captured from input device (streaming pvrecorder path)")

        final_text = " ".join(final_parts).strip()
        if final_text:
            return final_text
        return (last_interim or "").strip()


class NoSpeechCapturedError(RuntimeError):
    """Raised when recording finishes without detectable speech."""

    pass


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
    device_index: int | None = None,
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

    # Prefer pvrecorder path when device_index is provided.
    # This avoids ALSA open conflicts between porcupine(pvrecorder) and arecord.
    if device_index is not None:
        try:
            from pvrecorder import PvRecorder  # type: ignore
        except Exception as e:
            raise RuntimeError(
                "pvrecorder is required for device_index-based capture"
            ) from e

        frame_ms = 10
        frame_samples = int(rate * frame_ms / 1000)
        recorder = PvRecorder(frame_length=frame_samples, device_index=int(device_index))

        started = False
        started_ts: float | None = None
        silence_since_ts: float | None = None
        raw_audio = bytearray()
        deadline = time.time() + max_seconds

        try:
            recorder.start()
            while time.time() < deadline:
                samples = recorder.read()  # list[int16]
                if not samples:
                    continue

                acc = 0
                n = 0
                for s in samples:
                    acc += int(s) * int(s)
                    n += 1
                rms = int(math.sqrt(acc / n)) if n else 0

                chunk = bytearray()
                for s in samples:
                    chunk.extend(int(s).to_bytes(2, byteorder="little", signed=True))

                if not started:
                    if rms >= start_threshold_rms:
                        started = True
                        started_ts = time.time()
                        raw_audio.extend(chunk)
                        silence_since_ts = None
                    continue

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
                recorder.stop()
            except Exception:
                pass
            try:
                recorder.delete()
            except Exception:
                pass

        if not raw_audio:
            raise NoSpeechCapturedError("No audio captured from input device (pvrecorder path)")

        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(raw_audio))
        return

    # 10ms frames for lower endpointing latency
    frame_ms = 10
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
    if not raw_audio:
        raise NoSpeechCapturedError("No audio captured from input device (arecord busy or silence)")

    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(raw_audio))
