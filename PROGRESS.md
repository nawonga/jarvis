# PROGRESS.md
# Jarvis Progress Log

이 문서는 Jarvis 프로젝트의 현재 진척 상황과 다음 작업 포인트를 빠르게 복구하기 위한 상태 기록 문서다.

## Current Status
- Documentation scaffold already existed
- Wakeword / STT / TTS / intent parser / dispatcher baseline exists
- Local-first voice loop implemented in `src/jarvis/main.py`
- Node-aware normalized message contract scaffold added
- `config/settings.yaml` now includes `node` metadata
- `src/jarvis/contracts/message.py` added for normalized envelope generation
- `src/jarvis/contracts/routing.py` added for message type selection
- `src/jarvis/contracts/sink.py` added for JSONL sink persistence
- `src/jarvis/clients/openclaw_client.py` added for OpenClaw hook delivery
- `config/settings.yaml` now includes OpenClaw ingress config
- `main.py` now generates normalized JSON envelopes, appends them to `data/cache/normalized_messages.jsonl`, and POSTs them to OpenClaw `/hooks/jarvis-voice`
- Local delivery probe verified against OpenClaw hook ingress

## Not Yet Implemented
- Shared request/response/event contract across all projects
- Personal_Service direct adapter
- Home_IOT direct adapter
- Explicit room mention override parsing
- Physical-layout-driven multi-node config loader strategy

## Next Suggested Tasks
1. Add OpenClaw-side routing from Jarvis ingress to Personal_Service / Home_IOT
2. Standardize request/response/event types with interproject docs
3. Add explicit room mention override parsing
4. Add multi-node profile/config separation for living room vs bedroom
5. Add integration tests for normalized message generation and delivery

## Follow-up / Continuous Response Design Note (2026-04-01 ~ 2026-04-02)
- Current follow-up behavior was only partially stabilized.
- A more natural conversation model was identified during debugging:
  - follow-up timeout should start **after Pepper speech ends**
  - user speech during Pepper TTS should be buffered as a pending follow-up instead of being answered immediately
  - once Pepper finishes the current response, queued follow-up speech should be handled first
  - if no queued speech exists, a post-speech follow-up window should remain open
- This design was chosen because a start-based timer shortens real user response time whenever Pepper's answer is long.
