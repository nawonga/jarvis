# Changelog

이 문서는 **릴리즈 단위**로 Jarvis의 의미 있는 변경을 기록합니다.

---

## [Unreleased]

### Added
- Documentation hub + recovery docs:
  - `ARCHITECTURE.md`, `ROADMAP.md`, `RECOVERY_GUIDE.md`
  - `docs/` structure + `docs/setup/local_setup_rpi.md`
- Runtime policy enforcement + audit logging
- Conversation session (follow-up without wakeword, inactivity timeout)
- VAD-like recording to reduce latency + Whisper tuning knobs (`beam_size`)
- Google Cloud TTS engine (cloud-first) with local fallback and wake-response cache
- Google Cloud STT engine option (cloud-first) with local faster-whisper fallback
- YAML phrase router and reusable router helper for deterministic voice intent matching ahead of AI fallback:
  - `bin/intent_phrase_router.py`
  - `config/jarvis_intent_phrases.yaml`
- Jarvis/OpenClaw voice ingress regression tester with scenario artifacts:
  - `bin/test_jarvis_personal_flow.py`
- Deterministic spoken-response rules and routing notes:
  - `docs/jarvis-voice-response-rules.md`
  - `docs/jarvis-intent-routing.md`

### Changed
- `config/settings.yaml`: STT defaults tuned (model_size=base, beam_size=1)
- `config/settings.yaml`: TTS default provider switched to `google`
- `config/settings.yaml`: STT provider switched to `google` (with local fallback)
- `hooks/transforms/jarvis-voice.js` now prefers YAML phrase matching before regex fallback and can route personal requests into the deterministic Personal_Service bridge.
- Personal-service voice handling now covers time/date, weather, alarm list/create, and phone-finding flows with spoken bridge output and duplicate-reply suppression.
- Time responses were refined to answer with minute precision instead of coarse hour-only phrasing.

### Fixed
- Follow-up / continuous-turn flow was partially stabilized after feedback-state logging interfered with post-response turns; feedback persistence was disabled to restore the follow-up path first.
- `잘했어 / 아니야` handling was separated from normal requests so they are treated as feedback words instead of device/time/weather intents.
- Hook-side spoken fallback behavior was improved so unsupported or failed Personal_Service lookups return a deterministic spoken response instead of falling through silently.

### Planned
- Continuous-response UX should be reworked around **Pepper speech completion**, not speech start:
  - the effective follow-up window should be counted from **after Pepper finishes speaking**
  - user speech that arrives while Pepper is speaking should be **queued/pended**, not answered immediately
  - once Pepper finishes the current response, queued follow-up speech should be handled first, then a post-speech follow-up window should remain open
- This design direction was identified after observing that a start-based follow-up timer shortens practical user response time whenever Pepper's answer is long.

---

## [0.1.0] - 2026-02-16

### Added
- `MILESTONES.md`: 세션 복구를 위한 마일스톤 단위 기록
- Gemini 통합(옵션): `src/jarvis/core/llm/gemini_client.py`, `scripts/gemini_smoke_test.sh`
- 로컬 rule-based intent 파서 + dispatcher stub

### Changed
- Wakeword: 한국어 `.ppn` 사용을 위해 `porcupine_params_ko.pv`를 `model_path`로 연결
- Wakeword capture: `pvrecorder` + `device_index` 지정(Jabra USB)
- `jarvis.main`: one-shot → 루프(wake → greet → record → STT → intent → respond → repeat)
- `config/settings.yaml`: `gemini` 섹션 추가 및 로더 반영

### Fixed
- Wakeword 신뢰성 개선:
  - `PV_ACCESS_KEY`를 `~/.config/jarvis/secrets.env`에서 fallback 로드
  - Porcupine 언어 매칭(ko keyword vs en model) 이슈 해결
  - 오디오 입력 장치 선택 이슈 완화
  - pvrecorder ↔ arecord 충돌(device busy) 완화: wake 감지 후 캡처 장치 해제
- Gemini model 404(`gemini-1.5-flash`) → `gemini-flash-latest`로 기본 변경
- PipeWire 환경에서 TTS 재생 실패 완화: `pw-play`/`paplay` 우선, `aplay` fallback
