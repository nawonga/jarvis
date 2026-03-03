"""Pepper Potts (Jarvis) entry point - MVP.

Flow (MVP):
Wake word("페퍼") -> TTS greeting -> record once (TODO) -> STT (TODO)

Notes:
- Porcupine requires PV_ACCESS_KEY env var and a .ppn keyword file.
- Piper requires `piper` binary and a voice model.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from jarvis.config.loader import load_settings
from jarvis.config.secrets import load_secrets
from jarvis.logs.logger import build_logger
from jarvis.storage.sqlite import SqliteStorage
from jarvis.storage.base import CommandLog

from jarvis.policies import RateLimiter, check_safety, check_user_allowed

from jarvis.core.wakeword.engine import WakewordConfig, WakewordEngine
from jarvis.core.speech.tts import (
    EspeakTtsConfig,
    EspeakTtsEngine,
    GoogleCloudTtsConfig,
    GoogleCloudTtsEngine,
    PiperTtsConfig,
    PiperTtsEngine,
    TtsEngine,
)
from jarvis.core.speech.stt import SttConfig, SttEngine, record_wav_vad
from jarvis.core.intent.parser import parse_intent
from jarvis.core.router.dispatcher import dispatch_intent
from jarvis.core.llm.gemini_client import (
    DEFAULT_SYSTEM_PROMPT_KO,
    GeminiClient,
    GeminiConfig,
)


def main() -> None:
    load_secrets()
    settings = load_settings()

    logger = build_logger("jarvis", settings.paths.logs_dir)
    logger.info("Booting Pepper Potts")

    storage = SqliteStorage(settings.paths.db_path)
    storage.init_db()

    # Policies (MVP)
    rate_limiter = RateLimiter(min_interval_seconds=1.5)

    # NOTE: For now, we use a single static user identity.
    # In the future this can be resolved from wakeword speaker id or a login flow.
    default_user = os.environ.get("JARVIS_USER", "local")

    # Wakeword
    # Wakeword is Porcupine-based and requires PV_ACCESS_KEY.
    # For local development/testing of TTS/STT without wake word, set:
    #   JARVIS_SKIP_WAKEWORD=1
    skip_wakeword = os.environ.get("JARVIS_SKIP_WAKEWORD") == "1"
    # In skip-wakeword dev mode, default to one-shot to avoid repeated greetings.
    continuous = os.environ.get("JARVIS_CONTINUOUS") == "1"

    # Conversation session settings
    # After wakeword detection, keep listening without requiring another wake word.
    session_timeout_seconds = float(os.environ.get("JARVIS_SESSION_TIMEOUT_SECONDS", "20"))
    # TTS
    # NOTE: Piper Korean voices can be unstable; we support eSpeak as a reliable fallback.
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
    google_engine = GoogleCloudTtsEngine(
        GoogleCloudTtsConfig(
            language_code=settings.tts_engine.google_language_code,
            voice_name=settings.tts_engine.google_voice_name,
            speaking_rate=settings.tts_engine.google_speaking_rate,
            pitch=settings.tts_engine.google_pitch,
            output_device=settings.audio.output_device,
            debug=False,
        )
    )

    if settings.tts_engine.provider.lower() == "piper":
        tts = TtsEngine(primary=piper_engine, fallback=espeak_engine)
    elif settings.tts_engine.provider.lower() == "google":
        # Cloud-first: Google TTS primary, local fallback when network/auth fails.
        tts = TtsEngine(primary=google_engine, fallback=piper_engine)
    else:
        tts = TtsEngine(primary=espeak_engine, fallback=piper_engine)

    stt = SttEngine(
        SttConfig(
            model_size=settings.stt_engine.model_size,
            device=settings.stt_engine.device,
            compute_type=settings.stt_engine.compute_type,
            language=settings.stt_engine.language,
            beam_size=settings.stt_engine.beam_size,
        )
    )
    stt.start()

    gemini = None
    if settings.gemini.enabled:
        gemini = GeminiClient(
            GeminiConfig(
                model=settings.gemini.model,
                timeout_seconds=settings.gemini.timeout_seconds,
                max_output_tokens=settings.gemini.max_output_tokens,
            )
        )

    logger.info("Entering main loop")
    wake = None
    wake_cfg = None
    if not skip_wakeword:
        if not os.environ.get("PV_ACCESS_KEY"):
            raise RuntimeError(
                "PV_ACCESS_KEY environment variable is required for Porcupine. "
                "Export it (e.g., `export PV_ACCESS_KEY=...`) or run with JARVIS_SKIP_WAKEWORD=1"
            )
        wake_cfg = WakewordConfig(
            keyword_path=settings.wakeword_engine.keyword_path,
            model_path=settings.wakeword_engine.model_path,
            device_index=settings.wakeword_engine.device_index,
            sensitivity=settings.wakeword_engine.sensitivity,
        )
        wake = WakewordEngine(wake_cfg)

    # Prewarm wake response for cloud TTS to reduce wake-time latency.
    # If this fails, runtime still works via TtsEngine fallback.
    if settings.tts_engine.provider.lower() == "google":
        try:
            google_engine.synthesize_to_wav(
                settings.assistant.wake_response,
                settings.tts_engine.wake_response_cache_wav,
            )
            logger.info("Google wake response cache ready: %s", settings.tts_engine.wake_response_cache_wav)
        except Exception:
            logger.exception("Failed to prewarm Google wake response cache")

    while True:
        # 1) Wait for wake word
        if not skip_wakeword:
            assert wake is not None
            logger.info("Waiting for wake word: %s", settings.assistant.wake_word)

            # IMPORTANT: Release the capture device before we run `arecord` for STT.
            # Otherwise arecord can fail with: "Device or resource busy".
            wake.start()
            try:
                wake.wait_for_wake()
                logger.info("Wake word detected")
            finally:
                wake.stop()
                time.sleep(0.15)
        else:
            logger.warning("JARVIS_SKIP_WAKEWORD=1 set; skipping wake word")

        # 2) Start a conversation session
        # - In wakeword mode: greet once, then keep listening for follow-up without wakeword.
        # - In dev mode(skip wakeword): do not greet; default is one-shot.
        if not skip_wakeword:
            if settings.tts_engine.provider.lower() == "google":
                try:
                    google_engine.speak_cached(
                        settings.tts_engine.wake_response_cache_wav,
                        fallback_text=settings.assistant.wake_response,
                    )
                except Exception:
                    logger.exception("Cached wake response playback failed; using standard TTS")
                    tts.speak(settings.assistant.wake_response)
            else:
                tts.speak(settings.assistant.wake_response)
        session_started_ts = time.time()
        last_activity_ts = session_started_ts
        turn = 0

        while True:
            # End session if inactive
            if (time.time() - last_activity_ts) > session_timeout_seconds:
                logger.info("Session timeout (no speech for %ss) -> returning to wakeword", session_timeout_seconds)
                break

            # 3) Record once then transcribe
            tmp_wav = settings.paths.cache_dir / "last_command.wav"
            logger.info("Recording (VAD) to %s", tmp_wav)
            record_wav_vad(
                tmp_wav,
                device=settings.audio.input_device,
                rate=16000,
                max_seconds=8.0,
                start_threshold_rms=250,
                end_silence_seconds=0.8,
            )

            logger.info("Transcribing...")
            text = stt.transcribe_wav(tmp_wav)
            text = (text or "").strip()
            logger.info("STT text: %s", text)
            if not text:
                # No speech: keep waiting until timeout
                continue

            last_activity_ts = time.time()
            turn += 1

            # 4) Parse + dispatch
            intent = parse_intent(text)
            logger.info("Intent: domain=%s action=%s", intent.domain, intent.action)

            # Exit intent: stop session immediately and return to wakeword
            if intent.action == "exit":
                tts.speak("알겠어요. 대기할게요.")
                storage.save_command_log(
                    CommandLog(
                        ts_utc=datetime.now(timezone.utc).isoformat(),
                        user=default_user,
                        text=text,
                        intent=intent.action,
                        domain=intent.domain,
                        status="APPROVED",
                        result_summary="exit",
                    )
                )
                break

            # 4-1) Policy gate (safety / permission / rate-limit)
            decision = rate_limiter.check()
            if decision.approved:
                decision = check_user_allowed(default_user, action=intent.action, domain=intent.domain)
            if decision.approved:
                decision = check_safety(action=intent.action, domain=intent.domain)

            if not decision.approved:
                response = f"요청을 실행할 수 없어요: {decision.reason}"
                tts.speak(response)
                storage.save_command_log(
                    CommandLog(
                        ts_utc=datetime.now(timezone.utc).isoformat(),
                        user=default_user,
                        text=text,
                        intent=intent.action,
                        domain=intent.domain,
                        status="REJECTED",
                        result_summary=decision.reason,
                    )
                )
                continue

            # Local-first: only call Gemini when we don't know what to do.
            if intent.action == "unknown" and gemini is not None:
                logger.info("Intent unknown -> calling Gemini")
                try:
                    response = gemini.generate(text, DEFAULT_SYSTEM_PROMPT_KO)
                    logger.info(
                        "Gemini response len=%s preview=%r",
                        len(response),
                        (response[:80] + "…") if len(response) > 80 else response,
                    )
                except Exception:
                    logger.exception("Gemini failed")
                    response = "지금은 답변을 생성할 수 없어요. 잠시 후 다시 말해 주세요."
            else:
                response = dispatch_intent(intent)

            tts.speak(response)
            storage.save_command_log(
                CommandLog(
                    ts_utc=datetime.now(timezone.utc).isoformat(),
                    user=default_user,
                    text=text,
                    intent=intent.action,
                    domain=intent.domain,
                    status="APPROVED",
                    result_summary=response[:240] if response else None,
                )
            )

            # Dev mode default: one-shot unless explicitly set to continuous.
            if skip_wakeword and not continuous:
                logger.info(
                    "Dev mode one-shot complete; exiting (set JARVIS_CONTINUOUS=1 to loop)"
                )
                return


if __name__ == "__main__":
    main()
