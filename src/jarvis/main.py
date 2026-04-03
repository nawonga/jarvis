"""Pepper Potts (Jarvis) entry point - MVP."""

from __future__ import annotations

import os
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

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
from jarvis.core.speech.stt import (
    SttConfig,
    SttEngine,
    NoSpeechCapturedError,
    record_wav_vad,
)
from jarvis.core.speech.stt import GoogleCloudSttConfig, GoogleCloudSttEngine
from jarvis.core.intent.parser import parse_intent
from jarvis.core.router.dispatcher import dispatch_intent
from jarvis.core.speech.remote import SPEAKING_FLAG, start_response_listener
from jarvis.contracts import JsonlMessageSink, NodeContext, build_voice_request, select_message_type
from jarvis.core.followup.state import FollowupState, FollowupItem
from jarvis.core.followup.manager import (
    open_on_speaking_start, move_to_post_speaking, close_window, queue_followup,
    pop_next_followup, is_window_active, is_deadline_expired, infer_route_candidate
)
from jarvis.clients.openclaw_client import OpenClawClientConfig, OpenClawIngressClient
from jarvis.core.feedback import is_feedback_text, record_feedback, remember_turn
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
    message_sink = JsonlMessageSink(settings.paths.cache_dir / "normalized_messages.jsonl")
    node_ctx = NodeContext(
        node_id=settings.node.node_id,
        zone=settings.node.zone,
        audio_origin=settings.node.audio_origin,
    )
    openclaw_client = None
    if settings.openclaw_ingress.enabled and settings.openclaw_ingress.token:
        openclaw_client = OpenClawIngressClient(
            OpenClawClientConfig(
                enabled=settings.openclaw_ingress.enabled,
                hook_url=settings.openclaw_ingress.hook_url,
                token=settings.openclaw_ingress.token,
                timeout_seconds=settings.openclaw_ingress.timeout_seconds,
            )
        )

    # Policies (MVP)
    rate_limiter = RateLimiter(min_interval_seconds=1.5)
    default_user = os.environ.get("JARVIS_USER", "local")

    skip_wakeword = os.environ.get("JARVIS_SKIP_WAKEWORD") == "1"
    continuous = os.environ.get("JARVIS_CONTINUOUS") == "1"

    session_timeout_seconds = float(os.environ.get("JARVIS_SESSION_TIMEOUT_SECONDS", "20"))
    followup_timeout_seconds = float(os.environ.get("JARVIS_FOLLOWUP_TIMEOUT_SECONDS", "5"))
    handoff_wait_timeout_seconds = float(os.environ.get("JARVIS_HANDOFF_WAIT_TIMEOUT_SECONDS", "8"))
    handoff_speaking_grace_seconds = float(os.environ.get("JARVIS_HANDOFF_SPEAKING_GRACE_SECONDS", "2.0"))
    vad_max_seconds = float(os.environ.get("JARVIS_VAD_MAX_SECONDS", "5.0"))
    vad_start_threshold_rms = int(os.environ.get("JARVIS_VAD_START_THRESHOLD_RMS", "180"))
    vad_end_silence_seconds = float(os.environ.get("JARVIS_VAD_END_SILENCE_SECONDS", "0.4"))
    vad_min_record_seconds = float(os.environ.get("JARVIS_VAD_MIN_RECORD_SECONDS", "0.25"))
    stt_streaming = os.environ.get("JARVIS_STT_STREAMING", "1") == "1"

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
        tts = TtsEngine(primary=google_engine, fallback=piper_engine)
    else:
        tts = TtsEngine(primary=espeak_engine, fallback=piper_engine)

    # Start remote response listener (Egress channel)
    listener_port = int(os.environ.get("JARVIS_REMOTE_PORT", "5001"))
    start_response_listener(tts, port=listener_port)
    logger.info("Remote response listener started on port %s", listener_port)

    local_stt = SttEngine(
        SttConfig(
            model_size=settings.stt_engine.model_size,
            device=settings.stt_engine.device,
            compute_type=settings.stt_engine.compute_type,
            language=settings.stt_engine.language,
            beam_size=settings.stt_engine.beam_size,
        )
    )
    stt = local_stt
    stt_fallback = None
    if settings.stt_engine.provider.lower() == "google":
        stt = GoogleCloudSttEngine(
            GoogleCloudSttConfig(
                language_code=settings.stt_engine.google_language_code,
                sample_rate_hz=16000,
                model=settings.stt_engine.google_model,
            )
        )
        stt_fallback = local_stt

    stt.start()
    if stt_fallback is not None:
        stt_fallback.start()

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
    logger.info("STT streaming mode: %s", "on" if stt_streaming else "off")
    logger.info("OpenClaw ingress: %s", settings.openclaw_ingress.hook_url if settings.openclaw_ingress.enabled else "disabled")

    wake = None
    if not skip_wakeword:
        if not os.environ.get("PV_ACCESS_KEY"):
            raise RuntimeError("PV_ACCESS_KEY environment variable is required for Porcupine.")
        wake = WakewordEngine(WakewordConfig(
            keyword_path=settings.wakeword_engine.keyword_path,
            model_path=settings.wakeword_engine.model_path,
            device_index=settings.wakeword_engine.device_index,
            sensitivity=settings.wakeword_engine.sensitivity,
        ))

    if settings.tts_engine.provider.lower() == "google":
        try:
            google_engine.synthesize_to_wav(settings.assistant.wake_response, settings.tts_engine.wake_response_cache_wav)
        except Exception:
            logger.exception("Failed to prewarm Google wake response cache")

    while True:
        if os.environ.get("JARVIS_RUN_TEST_SCENARIO") == "1":
            logger.info("Running test scenario for follow-up window...")
            followup_state = FollowupState()
            session_started_ts = time.time()
            last_activity_ts = session_started_ts
            turn = 0

            # Simulate Pepper speaking and opening follow-up window
            SPEAKING_FLAG.exists.return_value = True
            open_on_speaking_start(followup_state, time.time(), followup_timeout_seconds)
            logger.info("Simulating Pepper speaking and opening follow-up window.")

            # Simulate barge-in (Pepper speaking)
            time.sleep(0.2)
            queue_followup(followup_state, "지금 몇 시야?", time.time(), infer_route_candidate("지금 몇 시야?"))
            logger.info("Queued '지금 몇 시야?' during simulated speaking.")

            time.sleep(0.2)
            queue_followup(followup_state, "오늘 날씨는?", time.time(), infer_route_candidate("오늘 날씨는?"))
            logger.info("Queued '오늘 날씨는?' during simulated speaking.")

            time.sleep(0.2)
            queue_followup(followup_state, "어항 몇 도야?", time.time(), infer_route_candidate("어항 몇 도야?"))
            logger.info("Queued '어항 몇 도야?' during simulated speaking.")

            # Simulate Pepper stopping speaking
            SPEAKING_FLAG.exists.return_value = False
            move_to_post_speaking(followup_state, time.time(), followup_timeout_seconds)
            logger.info("Simulating Pepper stopped speaking. Post-speaking window active.")
            followup_state.speech_pause_logged = False # Ensure this is reset for post-speaking processing

            # Process queued items
            while followup_state.queue or is_window_active(followup_state, time.time()):
                now_ts = time.time()
                if is_deadline_expired(followup_state, now_ts):
                    logger.info("Simulated follow-up timeout -> breaking test scenario.")
                    break

                if followup_state.queue and not SPEAKING_FLAG.exists():
                    item = pop_next_followup(followup_state)
                    if item:
                        logger.info("Processing queued follow-up: %s", item.text)
                        handle_user_text(item.text, followup_state)
                        last_activity_ts = now_ts # Update activity to keep session alive during processing
                    time.sleep(0.01) # Small sleep to avoid tight loop
                elif not followup_state.queue and is_window_active(followup_state, now_ts):
                    # No pending follow-ups, but window still active. Wait for timeout or new barge-in
                    time.sleep(0.1)
                else:
                    break # No more queue and window closed

            close_window(followup_state)
            logger.info("Follow-up window test scenario finished. Exiting Jarvis test mode.")
            return # Exit main function after test scenario

        # 기존 wakeword 및 STT 루프 시작
        if not skip_wakeword:
            assert wake is not None
            logger.info("Waiting for wake word: %s", settings.assistant.wake_word)
            wake.start()
            try:
                wake.wait_for_wake()
                logger.info("Wake word detected")
            finally:
                wake.stop()
                time.sleep(0.15)
        else:
            logger.warning("JARVIS_SKIP_WAKEWORD=1 set; skipping wake word")

        if not skip_wakeword:
            if settings.tts_engine.provider.lower() == "google":
                try:
                    google_engine.speak_cached(settings.tts_engine.wake_response_cache_wav, fallback_text=settings.assistant.wake_response)
                except Exception:
                    logger.info("TTS would speak (fallback): %s", settings.assistant.wake_response) # tts.speak(settings.assistant.wake_response)
            else:
                logger.info("TTS would speak (fallback): %s", settings.assistant.wake_response) # tts.speak(settings.assistant.wake_response)

        session_started_ts = time.time()
        last_activity_ts = session_started_ts
        followup_state = FollowupState()
        turn = 0

        def handle_user_text(text: str, current_followup_state: FollowupState) -> str:
            nonlocal last_activity_ts, turn
            text = (text or "").strip()
            if not text:
                return "continue"
            logger.info("STT text: %s", text)
            last_activity_ts = time.time()
            close_window(current_followup_state) # Reset followup state on new turn
            turn += 1

            if is_feedback_text(text):
                kind = record_feedback(text)
                logger.info("Voice feedback captured: %s", kind)
                move_to_post_speaking(current_followup_state, time.time(), followup_timeout_seconds)
                return "continue" 

            intent = parse_intent(text)
            logger.info("Intent: domain=%s action=%s", intent.domain, intent.action)

            handover_success = False
            envelope = build_voice_request(text=text, user=default_user, node=node_ctx, target="openclaw", message_type=select_message_type(intent))
            message_sink.emit(envelope)
            if openclaw_client:
                try:
                    openclaw_client.send_envelope(envelope)
                    handover_success = True
                except Exception:
                    logger.exception("Failed to deliver message to OpenClaw")

            if intent.action == "exit":
                logger.info("TTS would speak: 알겠어요. 대기할게요.") # tts.speak("알겠어요. 대기할게요.")
                return "break"

            if handover_success:
                logger.info("Handed over to OpenClaw, waiting briefly for Pepper speech before opening follow-up window.")
                wait_started = time.time()
                observed_speaking = False
                while (time.time() - wait_started) < handoff_wait_timeout_seconds:
                    elapsed = time.time() - wait_started
                    speaking_now = SPEAKING_FLAG.exists()
                    if speaking_now:
                        observed_speaking = True
                    if observed_speaking and not speaking_now:
                        logger.info("Pepper speech finished; follow-up window opened.")
                        break
                    if not observed_speaking and elapsed >= handoff_speaking_grace_seconds:
                        logger.info("Pepper speech was not observed within grace window; opening follow-up window early.")
                        break
                    time.sleep(0.1)
                remember_turn(utterance=text, route='openclaw_handoff', note='handoff_success')
                # OpenClaw handoff 직후에는 Pepper가 말하기 시작할 것이므로, speaking 시작으로 follow-up window를 연다.
                open_on_speaking_start(current_followup_state, time.time(), followup_timeout_seconds)
                logger.info("OpenClaw handed over; follow-up window opened.")
                return "continue" 

            decision = rate_limiter.check()
            if decision.approved:
                decision = check_user_allowed(default_user, action=intent.action, domain=intent.domain)
            if decision.approved:
                decision = check_safety(action=intent.action, domain=intent.domain)

            if not decision.approved:
                logger.info("TTS would speak: 요청을 실행할 수 없어요: %s", decision.reason) # tts.speak(f"요청을 실행할 수 없어요: {decision.reason}")
                return "continue"

            if intent.action == "unknown" and gemini is not None:
                try:
                    response = gemini.generate(text, DEFAULT_SYSTEM_PROMPT_KO)
                except Exception:
                    response = "지금은 답변을 생성할 수 없어요."
            else:
                response = dispatch_intent(intent)

            tts.speak(response)
            logger.info("TTS would speak: %s", response)
            storage.save_command_log(CommandLog(ts_utc=datetime.now(timezone.utc).isoformat(), user=default_user, text=text, intent=intent.action, domain=intent.domain, status="APPROVED", result_summary=response[:240]))
            remember_turn(utterance=text, route=f"local:{intent.domain}:{intent.action}", note=response[:240])
            open_on_speaking_start(current_followup_state, time.time(), followup_timeout_seconds) # TTS 발화 시작 시 follow-up window 오픈
            logger.info("Listening for follow-up request with Pepper speaking.")

            if skip_wakeword and not continuous:
                return "return"
            return "continue"

        while True:
            now_ts = time.time()
            if (now_ts - last_activity_ts) > session_timeout_seconds:
                logger.info("Session timeout -> returning to wakeword")
                break

            # Pepper가 말하는 중일 때, barge-in follow-up 요청을 큐에 적재.
            if SPEAKING_FLAG.exists():
                if not current_followup_state.speech_pause_logged:
                    logger.info("Pepper is speaking; listening for barge-in follow-up requests.")
                    current_followup_state.speech_pause_logged = True

                tmp_wav = settings.paths.cache_dir / "last_command.wav"
                stt_device_index = settings.wakeword_engine.device_index if (not skip_wakeword and settings.wakeword_engine.provider.lower() == "porcupine") else None
                remaining = max(0.5, followup_deadline_ts - now_ts)
                capture_max_seconds = min(1.5, vad_max_seconds, remaining)
                try:
                    text = ""
                    if stt_streaming and settings.stt_engine.provider.lower() == "google" and stt_device_index is not None and isinstance(stt, GoogleCloudSttEngine):
                        text = stt.transcribe_streaming_pvrecorder(device_index=stt_device_index, sample_rate_hz=16000, max_seconds=capture_max_seconds, start_threshold_rms=vad_start_threshold_rms, end_silence_seconds=vad_end_silence_seconds)
                    else:
                        record_wav_vad(tmp_wav, device=settings.audio.input_device, device_index=stt_device_index, rate=16000, max_seconds=capture_max_seconds, start_threshold_rms=vad_start_threshold_rms, end_silence_seconds=vad_end_silence_seconds, min_record_seconds=vad_min_record_seconds)
                        text = stt.transcribe_wav(tmp_wav)
                except NoSpeechCapturedError:
                    time.sleep(0.05)
                    continue
                except Exception:
                    logger.exception("Barge-in capture failed. Retrying...")
                    time.sleep(0.1)
                    continue

                text = (text or "").strip()
                if text:
                    queue_followup(current_followup_state, text, time.time(), infer_route_candidate(text))
                    logger.info("Queued barge-in follow-up while Pepper was speaking: %s", text)
                    last_activity_ts = time.time()
                    # 발화 중에는 deadline을 새로 설정하지 않고, 발화 종료 시 설정
                continue

            # Pepper 발화가 방금 끝났고, 큐에 대기 중인 follow-up이 있다면 처리.
            if current_followup_state.speech_pause_logged and not SPEAKING_FLAG.exists():
                move_to_post_speaking(current_followup_state, now_ts, followup_timeout_seconds)
                current_followup_state.speech_pause_logged = False # 발화 종료 처리 완료
                
                if current_followup_state.queue:
                    item = pop_next_followup(current_followup_state)
                    if item:
                        logger.info("Pepper speech finished; processing queued barge-in follow-up: %s", item.text)
                        result = handle_user_text(item.text, current_followup_state)
                        if result == "break":
                            break
                        if result == "return":
                            return
                        continue
                logger.info("Pepper speech finished; follow-up capture resumed with a fresh %.1f second window.", followup_timeout_seconds)

            # 발화 중이 아니고, 큐에 대기 중인 follow-up이 있다면 처리. (post_speaking 기간 포함)
            if current_followup_state.queue and not SPEAKING_FLAG.exists():
                item = pop_next_followup(current_followup_state)
                if item:
                    logger.info("Processing queued follow-up request: %s", item.text)
                    result = handle_user_text(item.text, current_followup_state)
                    if result == "break":
                        break
                    if result == "return":
                        return
                    continue

            # follow-up window가 만료되었는지 확인
            if is_deadline_expired(current_followup_state, now_ts):
                logger.info("Follow-up timeout -> returning to wakeword")
                close_window(current_followup_state)
                break

            tmp_wav = settings.paths.cache_dir / "last_command.wav"
            stt_device_index = settings.wakeword_engine.device_index if (not skip_wakeword and settings.wakeword_engine.provider.lower() == "porcupine") else None
            capture_max_seconds = vad_max_seconds
            if is_window_active(current_followup_state, now_ts):
                remaining = max(0.5, (current_followup_state.deadline_at or now_ts) - now_ts)
                capture_max_seconds = min(vad_max_seconds, remaining)

            try:
                text = ""
                if stt_streaming and settings.stt_engine.provider.lower() == "google" and stt_device_index is not None and isinstance(stt, GoogleCloudSttEngine):
                    text = stt.transcribe_streaming_pvrecorder(device_index=stt_device_index, sample_rate_hz=16000, max_seconds=capture_max_seconds, start_threshold_rms=vad_start_threshold_rms, end_silence_seconds=vad_end_silence_seconds)
                else:
                    record_wav_vad(tmp_wav, device=settings.audio.input_device, device_index=stt_device_index, rate=16000, max_seconds=capture_max_seconds, start_threshold_rms=vad_start_threshold_rms, end_silence_seconds=vad_end_silence_seconds, min_record_seconds=vad_min_record_seconds)
                    text = stt.transcribe_wav(tmp_wav)
            except NoSpeechCapturedError:
                if is_window_active(current_followup_state, now_ts):
                    time.sleep(0.05)
                else:
                    time.sleep(0.15)
                continue
            except Exception:
                logger.exception("Recording failed. Retrying...")
                time.sleep(0.25)
                continue

            result = handle_user_text(text, followup_state)
            if result == "break":
                break
            if result == "return":
                return


if __name__ == "__main__":
    main()
