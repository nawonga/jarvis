# FOLLOWUP_WINDOW.md
# Pepper Follow-up Window Design

## 목적
Pepper가 말하는 도중이나 말이 끝난 직후 들어오는 후속 질문을 자연스럽게 이어받기 위한 설계 문서야.

목표는 다음과 같아:
- Pepper 발화 중 끼어드는 짧은 후속 질문을 놓치지 않기
- 발화 종료 직후 짧은 시간 동안 follow-up을 허용하기
- 들어온 요청을 바로 섞어 처리하지 않고 큐에 넣었다가 안전하게 순차 처리하기
- Personal_Service, Aqua-DCS, Home_IOT, OpenClaw 질의를 같은 follow-up 흐름 안에서 다룰 수 있게 하기
- 아직 구현 안 된 기능은 Pepper가 명확하게 "아직 구현 안 됐어"라고 말하게 하기

---

## 핵심 동작 원칙

### 1. Follow-up window open 시점
Follow-up window는 Pepper 발화 **시작 시점**에 열린다.

상태 예시:
- `followup_open = true`
- `followup_source = pepper_speaking`
- `window_opened_at = t0`

---

### 2. Follow-up window 유지 시점
Pepper 발화가 끝난 뒤에도 **5초간 추가 유지**한다.

즉:
- 발화 시작 ~ 발화 종료까지: 열림
- 발화 종료 후 5초: 계속 열림
- 그 이후: 닫힘

---

### 3. Follow-up window 동안 들어온 요청 처리 방식
이 기간 동안 들어온 요청은 **즉시 실행하지 않고 큐에 적재**한다.

이유:
- Pepper가 말하는 도중 응답이 겹치면 안 됨
- 중간에 STT가 여러 조각으로 나뉘어 들어올 수 있음
- 순차 처리 보장이 필요함

큐 원칙:
- FIFO 기본
- 요청마다 timestamp 부여
- request_id / trace_id 유지
- 동일 utterance 중복 감지 가능하면 dedupe

---

### 4. Pepper 발화 종료 후 처리
Pepper 발화가 완전히 끝나면:
1. follow-up queue를 확인
2. 5초 window 안에서 들어온 요청을 순서대로 처리
3. 새 발화가 다시 시작되면 새 window로 전환

---

## 상태 머신 제안

Pepper/Jarvis 상태:
- `idle`
- `listening`
- `processing`
- `speaking`
- `followup_wait`

### 상태 전이
- `idle -> listening`
- `listening -> processing`
- `processing -> speaking`
- `speaking -> followup_wait`
- `followup_wait -> processing` (큐에 요청 있으면)
- `followup_wait -> idle` (5초 경과 + 큐 없음)

---

## Follow-up Queue 객체

최소 필드:
- `request_id`
- `trace_id`
- `text`
- `received_at`
- `source`
- `route_candidate`
- `priority`
- `status` (`queued / processing / done / dropped / unsupported`)

선택 필드:
- `audio_origin`
- `zone`
- `session_state`
- `raw_envelope`

---

## 도메인 라우팅 원칙
Follow-up 요청은 아래 도메인을 포함할 수 있어:
- Personal_Service
- Aqua-DCS
- Home_IOT
- OpenClaw 일반 질의

예시:
1. "지금 몇 시야?"
2. "오늘 날씨는?"
3. "지금 어항 몇 도야?"

이런 연속 질문은 같은 follow-up 흐름 안에 들어오더라도
각 요청은 **독립 request**로 큐에 적재하고,
도메인별 라우팅만 다르게 처리해.

즉:
- 시간 → Personal_Service
- 날씨 → Personal_Service
- 수조 온도 → Aqua-DCS

---

## Aqua-DCS 연속 질의 원칙
Aqua-DCS 관련 짧은 후속 질문도 follow-up queue에 들어갈 수 있어야 해.

예:
- "지금 몇 도야?"
- "ph는?"
- "염도는 어때?"

단, 이때도 원칙은 같아:
- Jarvis는 인터페이스/라우터
- Alan/OpenClaw는 필요 시 해석 보조
- Aqua-DCS는 실제 도메인 응답 책임

---

## 미구현 기능 응답 원칙
구현 안 된 기능은 조용히 실패하면 안 돼.
Pepper는 반드시 명확히 말해야 해.

권장 문구:
- "그건 아직 구현 안 됐어."
- "아직 그 기능은 연결 안 됐어."
- "그 요청은 아직 처리 못 해."

세부 규칙:
1. 내부 에러 문구를 그대로 읽지 않기
2. stack trace / raw JSON / UUID 읽지 않기
3. 사람 기준으로 짧고 분명하게 말하기
4. 가능하면 대체 가능한 질문을 유도하기

예:
- "그건 아직 구현 안 됐어. 대신 지금 날씨나 알람은 처리할 수 있어."

---

## 충돌 방지 원칙
### 발화 중 새 요청
- 큐 적재만
- 즉시 응답 금지

### 이미 processing 중 추가 요청
- follow-up window가 열려 있으면 큐 적재
- 아니면 일반 새 요청으로 처리

### 동일 요청 반복 입력
- 짧은 시간 내 동일 문장 반복이면 dedupe 가능

---

## 우선순위 원칙
기본 우선순위:
- emergency
- high
- normal
- low

Follow-up queue에서는 기본 FIFO를 쓰되,
위험/긴급 질의는 선처리 가능하도록 설계해.

예:
- "불 꺼졌어?"
- "경보 울렸어?"
- "어항 이상 없어?"

---

## 구현 포인트

### Jarvis 쪽 필요 항목
- Pepper 발화 시작 이벤트
- Pepper 발화 종료 이벤트
- followup window timer
- queued utterance storage
- speaking 중 입력 감지

### OpenClaw / Hook 쪽 필요 항목
- request envelope에 follow-up 메타 포함
- queued request 처리 진입점
- route_candidate 보존
- unsupported response 규칙 통일

### 추천 메타 필드
- `followup_window_open: true|false`
- `followup_phase: speaking|post_speaking`
- `queued: true|false`
- `queued_at`
- `window_expires_at`

---

## 1차 구현 범위
### Phase 1
- Pepper 발화 시작 시 window open
- Pepper 발화 종료 후 5초 유지
- 그 사이 입력은 queue 적재
- 발화 종료 후 queue 순차 처리
- unsupported fallback 문구 통일

### Phase 2
- 중복 utterance dedupe
- 우선순위 반영
- route_candidate 힌트 최적화
- follow-up 묶음 trace 관리

### Phase 3
- 다단 후속 질의 context chaining
- 도메인별 follow-up 정책 분기
- 사용자별 follow-up 성향 튜닝

---

## 성공 기준
이 기능이 구현되면 다음이 자연스럽게 돼야 해:

1. Pepper가 말하는 도중 사용자가 짧게 추가 질문함
2. Pepper가 말을 끊지 않고 마무리함
3. 후속 질문은 큐에 들어감
4. 발화 끝난 뒤 5초 안이면 그 질문을 이어서 처리함
5. 시간 / 날씨 / 알람 / Aqua-DCS 질의가 섞여도 순서대로 답함
6. 구현 안 된 기능은 Pepper가 자연스럽게 못 한다고 말함

---

## 한 줄 요약
Pepper follow-up window는
**발화 시작부터 발화 종료 후 5초까지 후속 질문을 큐에 모아두고,
발화가 끝난 뒤 순차 처리하는 음성 연속 질의 제어 계층**이야.
