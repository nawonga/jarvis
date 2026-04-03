"""Configuration loader.

Rules:
- All runtime data paths must resolve under project_root/data.
- Config is the single source of truth for paths.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except Exception as e:  # pragma: no cover
    yaml = None


@dataclass(frozen=True)
class Paths:
    project_root: Path
    db_path: Path
    logs_dir: Path
    cache_dir: Path


@dataclass(frozen=True)
class AquaDcsIntegration:
    base_url: str


@dataclass(frozen=True)
class OpenClawIngress:
    enabled: bool = False
    hook_url: str = "http://127.0.0.1:18789/hooks/jarvis-voice"
    token: str = ""
    timeout_seconds: float = 10.0


@dataclass(frozen=True)
class Audio:
    input_device: str | None = None
    output_device: str | None = None


@dataclass(frozen=True)
class Assistant:
    name: str = "페퍼포츠"
    wake_word: str = "페퍼"
    wake_response: str = "페퍼입니다. 무엇을 도와드릴까요?"


@dataclass(frozen=True)
class Node:
    node_id: str = "jarvis-default"
    zone: str = "unknown"
    audio_origin: str = "unknown"
    site_id: str = "mirai-home-01"


@dataclass(frozen=True)
class WakewordEngineSettings:
    provider: str = "porcupine"
    keyword_path: Path = Path("config/wakeword/pepper.ppn")
    model_path: Path | None = None
    device_index: int | None = None
    sensitivity: float = 0.6


@dataclass(frozen=True)
class SttEngineSettings:
    # provider: "faster-whisper" | "google"
    provider: str = "faster-whisper"
    model_size: str = "small"
    device: str = "cpu"
    compute_type: str = "int8"
    language: str = "ko"
    beam_size: int = 1
    google_language_code: str = "ko-KR"
    google_model: str = "latest_short"


@dataclass(frozen=True)
class TtsEngineSettings:
    # provider: "piper" | "espeak" | "google"
    provider: str = "espeak"

    # Piper
    voice: str = "ko_KR-kss-medium"
    model_path: Path = Path("data/models/piper/piper-kss-korean.onnx")
    config_path: Path = Path("data/models/piper/piper-kss-korean.onnx.json")

    # eSpeak-ng (bundled with vendor/piper)
    espeak_bin: Path = Path("vendor/piper/espeak-ng")
    espeak_voice: str = "ko"
    espeak_speed: int = 140

    # Google Cloud TTS
    google_language_code: str = "ko-KR"
    google_voice_name: str = "ko-KR-Chirp3-HD-Aoede"
    google_speaking_rate: float = 1.0
    google_pitch: float = 0.0
    wake_response_cache_wav: Path = Path("data/cache/wake_response_google.wav")


@dataclass(frozen=True)
class GeminiSettings:
    """Gemini (Google AI Studio) settings.

    API key is loaded from env (recommended via ~/.config/jarvis/secrets.env)
    under: GEMINI_API_KEY
    """

    enabled: bool = False
    model: str = "gemini-1.5-flash"
    timeout_seconds: float = 20.0
    max_output_tokens: int = 256


@dataclass(frozen=True)
class Settings:
    paths: Paths
    timezone: str
    language: str
    aqua_dcs: AquaDcsIntegration
    openclaw_ingress: OpenClawIngress
    audio: Audio
    assistant: Assistant
    node: Node
    wakeword_engine: WakewordEngineSettings
    stt_engine: SttEngineSettings
    tts_engine: TtsEngineSettings
    gemini: GeminiSettings


def _require_yaml() -> None:
    if yaml is None:
        raise RuntimeError(
            "PyYAML is required to load config/settings.yaml. Install with: pip install pyyaml"
        )


def _resolve_path(project_root: Path, p: str) -> Path:
    # treat config value as project-root-relative by default
    candidate = Path(p)
    if not candidate.is_absolute():
        candidate = project_root / candidate
    return candidate.resolve()


def load_settings(project_root: Path | None = None) -> Settings:
    """Load settings.yaml and convert path strings to Path objects."""
    _require_yaml()

    if project_root is None:
        # src/jarvis/config/loader.py -> project root
        project_root = Path(__file__).resolve().parents[3]

    config_path = project_root / "config" / "settings.yaml"
    raw: dict[str, Any] = yaml.safe_load(config_path.read_text()) or {}

    paths_raw = raw.get("paths", {})
    paths = Paths(
        project_root=project_root.resolve(),
        db_path=_resolve_path(project_root, paths_raw.get("db_path", "data/db/jarvis.db")),
        logs_dir=_resolve_path(project_root, paths_raw.get("logs_dir", "data/logs")),
        cache_dir=_resolve_path(project_root, paths_raw.get("cache_dir", "data/cache")),
    )

    runtime_raw = raw.get("runtime", {})
    integrations_raw = raw.get("integrations", {})
    aqua_raw = integrations_raw.get("aqua_dcs", {})
    openclaw_raw = integrations_raw.get("openclaw", {})

    audio_raw = raw.get("audio", {})
    assistant_raw = raw.get("assistant", {})
    node_raw = raw.get("node", {})
    wakeword_engine_raw = raw.get("wakeword_engine", {})
    stt_engine_raw = raw.get("stt_engine", {})
    tts_engine_raw = raw.get("tts_engine", {})
    gemini_raw = raw.get("gemini", {})

    return Settings(
        paths=paths,
        timezone=runtime_raw.get("timezone", "Asia/Seoul"),
        language=runtime_raw.get("language", "ko-KR"),
        aqua_dcs=AquaDcsIntegration(base_url=aqua_raw.get("base_url", "http://jm-pi:8000")),
        openclaw_ingress=OpenClawIngress(
            enabled=bool(openclaw_raw.get("enabled", False)),
            hook_url=openclaw_raw.get("hook_url", "http://127.0.0.1:18789/hooks/jarvis-voice"),
            token=openclaw_raw.get("token", ""),
            timeout_seconds=float(openclaw_raw.get("timeout_seconds", 10.0)),
        ),
        audio=Audio(
            input_device=audio_raw.get("input_device"),
            output_device=audio_raw.get("output_device"),
        ),
        assistant=Assistant(
            name=assistant_raw.get("name", "페퍼포츠"),
            wake_word=assistant_raw.get("wake_word", "페퍼"),
            wake_response=assistant_raw.get(
                "wake_response", "페퍼입니다. 무엇을 도와드릴까요?"
            ),
        ),
        node=Node(
            node_id=node_raw.get("node_id", "jarvis-default"),
            zone=node_raw.get("zone", "unknown"),
            audio_origin=node_raw.get("audio_origin", node_raw.get("zone", "unknown")),
            site_id=node_raw.get("site_id", "mirai-home-01"),
        ),
        wakeword_engine=WakewordEngineSettings(
            provider=wakeword_engine_raw.get("provider", "porcupine"),
            keyword_path=_resolve_path(
                project_root, wakeword_engine_raw.get("keyword_path", "config/wakeword/pepper.ppn")
            ),
            model_path=(
                _resolve_path(project_root, wakeword_engine_raw["model_path"])
                if wakeword_engine_raw.get("model_path")
                else None
            ),
            device_index=(
                int(wakeword_engine_raw["device_index"])
                if wakeword_engine_raw.get("device_index") is not None
                else None
            ),
            sensitivity=float(wakeword_engine_raw.get("sensitivity", 0.6)),
        ),
        stt_engine=SttEngineSettings(
            provider=stt_engine_raw.get("provider", "faster-whisper"),
            model_size=stt_engine_raw.get("model_size", "small"),
            device=stt_engine_raw.get("device", "cpu"),
            compute_type=stt_engine_raw.get("compute_type", "int8"),
            language=stt_engine_raw.get("language", "ko"),
            beam_size=int(stt_engine_raw.get("beam_size", 1)),
            google_language_code=stt_engine_raw.get("google_language_code", "ko-KR"),
            google_model=stt_engine_raw.get("google_model", "latest_short"),
        ),
        tts_engine=TtsEngineSettings(
            provider=tts_engine_raw.get("provider", "espeak"),
            voice=tts_engine_raw.get("voice", "ko_KR-kss-medium"),
            model_path=_resolve_path(
                project_root,
                tts_engine_raw.get(
                    "model_path", "data/models/piper/piper-kss-korean.onnx"
                ),
            ),
            config_path=_resolve_path(
                project_root,
                tts_engine_raw.get(
                    "config_path", "data/models/piper/piper-kss-korean.onnx.json"
                ),
            ),
            espeak_bin=_resolve_path(
                project_root,
                tts_engine_raw.get("espeak_bin", "vendor/piper/espeak-ng"),
            ),
            espeak_voice=tts_engine_raw.get("espeak_voice", "ko"),
            espeak_speed=int(tts_engine_raw.get("espeak_speed", 140)),
            google_language_code=tts_engine_raw.get("google_language_code", "ko-KR"),
            google_voice_name=tts_engine_raw.get("google_voice_name", "ko-KR-Chirp3-HD-Aoede"),
            google_speaking_rate=float(tts_engine_raw.get("google_speaking_rate", 1.0)),
            google_pitch=float(tts_engine_raw.get("google_pitch", 0.0)),
            wake_response_cache_wav=_resolve_path(
                project_root,
                tts_engine_raw.get("wake_response_cache_wav", "data/cache/wake_response_google.wav"),
            ),
        ),
        gemini=GeminiSettings(
            enabled=bool(gemini_raw.get("enabled", False)),
            model=gemini_raw.get("model", "gemini-1.5-flash"),
            timeout_seconds=float(gemini_raw.get("timeout_seconds", 20.0)),
            max_output_tokens=int(gemini_raw.get("max_output_tokens", 256)),
        ),
    )
