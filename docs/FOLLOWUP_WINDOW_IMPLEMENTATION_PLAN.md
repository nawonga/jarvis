# FOLLOWUP_WINDOW_IMPLEMENTATION_PLAN.md
# Pepper Follow-up Window Implementation Plan

## 목표
이 문서는 `FOLLOWUP_WINDOW.md` 설계를 실제 Jarvis/OpenClaw 동작으로 옮기기 위한 구현 계획서야.

목표 기능:
1. Pepper 발화 시작 시 follow-up window open
2. Pepper 발화 종료 후 5초 유지
3. 이 기간 동안 들어온 요청은 큐에 적재
4. 발화 종료 후 큐를 순차 처리
5. 시간 / 날씨 / 알람 / Aqua-DCS 요청까지 연속 질의로 다룰 수 있게 만들기
6. 미구현 기능은 Pepper가 자연스럽게 fallback 문구로 응답하기

---

## 구현 범위 분리

### A. Jarvis 쪽 책임
Jarvis는 음성 입출력과 발화 상태를 제일 먼저 알 수 있으니까,
follow-up window 상태의 **원천 소유자**가 되는 게 좋아.

Jarvis 책임:
- Pepper 발화 시작 이벤트 발생
- Pepper 발화 종료 이벤트 발생
- 발화 상태(`speaking`, `followup_wait`) 유지
- 후속 입력 수신 시 queue 적재
- follow-up metadata를 OpenClaw에 전달

### B. OpenClaw 쪽 책임
OpenClaw는 의미 해석과 도메인 라우팅을 담당하니까,
queue에서 꺼낸 요청을 실제 처리하는 **상위 실행 계층**이 돼.

OpenClaw 책임:
- queued request 해석
- domain route 결정
- unsupported fallback 일관화
- Personal_Service / Aqua-DCS / Home_IOT / 일반 질의 분기

---

## 추천 상태 모델

### Jarvis state
- `idle`
- `listening`
- `processing`
- `speaking`
- `followup_wait`

### Follow-up state fields
- `followup_open: bool`
- `followup_phase: speaking | post_speaking | closed`
- `window_opened_at: epoch_ms`
- `window_expires_at: epoch_ms`
- `queue_depth: int`

---

## 추천 데이터 구조

파일 예시:
- `data/followup_state.json`
- 또는 Jarvis 내부 메모리 큐

예시 구조:
```json
{
  "followupOpen": true,
  "phase": "post_speaking",
  "windowOpenedAt": 1775160000000,
  "windowExpiresAt": 1775160005000,
  "queue": [
    {
      "requestId": "req-001",
      "traceId": "trace-001",
      "text": "지금 날씨 어때",
      "receivedAt": 1775160001200,
      "routeCandidate": "personal_service",
      "status": "queued"
    }
  ]
}
```

---

## 구현 단계

## Phase 1 — 최소 동작 구현

### 목표
- 발화 시작/종료 이벤트 감지
- follow-up window 열고 닫기
- 후속 입력 queue 적재
- 발화 종료 후 queue 순차 처리

### 수정 후보 파일
Jarvis 프로젝트 기준:
- `src/.../tts or speaker manager`
- `src/.../voice session manager`
- `src/.../stt input handler`
- `src/.../request dispatcher`

정확한 파일명은 현재 Jarvis 구조를 읽고 맞춰야 해.

### 구현 포인트
#### 1. Pepper 발화 시작 hook
Pepper가 실제 TTS를 시작하는 순간:
- `followup_open = true`
- `phase = speaking`
- window 시작 시각 기록

#### 2. Pepper 발화 종료 hook
발화 종료 순간:
- `phase = post_speaking`
- `window_expires_at = now + 5000ms`

#### 3. STT 입력 수신 시 분기
새 입력이 들어왔을 때:
- follow-up window 열려 있으면 → queue 적재
- 아니면 → 일반 요청 처리

#### 4. post_speaking timer
5초 타이머 종료 시:
- queue 비어 있으면 `idle`
- queue 있으면 순차 처리 시작

---

## Phase 2 — 안정화

### 목표
- 중복 요청 dedupe
- 짧은 STT 조각 합치기
- route candidate 강화

### 구현 포인트
#### 1. dedupe
짧은 시간 내 동일 텍스트 반복이면 버리거나 병합

예:
- "지금 날씨"
- "지금 날씨 어때"

#### 2. partial utterance merge
STT가 조각으로 들어오는 경우,
짧은 유예 시간(예: 300~700ms) 동안 합칠 수 있음

#### 3. route hint
간단 키워드 기준으로 routeCandidate 미리 태깅
- 날씨 / 알람 / 시간 → `personal_service`
- 어항 / 온도 / ph / 염도 → `aqua_dcs`
- 조명 / 커튼 / 에어컨 → `home_iot`

---

## Phase 3 — 고급화

### 목표
- follow-up chain context
- 우선순위 반영
- 위험 질의 선처리

### 예
- "지금 몇 시야"
- "날씨는?"
- "어항 몇 도야?"
- "거실 불은 켜져 있어?"

이런 연속 요청을 하나의 trace 묶음으로 관리할 수 있음

---

## OpenClaw hook 연동 포인트

현재 Jarvis → OpenClaw는 hook transform 구조를 쓰고 있어.

추천 envelope 메타 추가:
```json
{
  "followup_window_open": true,
  "followup_phase": "post_speaking",
  "queued": true,
  "queued_at": 1775160001200,
  "window_expires_at": 1775160005000
}
```

이렇게 하면 OpenClaw가:
- 지금 이 요청이 일반 요청인지
- follow-up 큐에서 온 요청인지
알 수 있어.

---

## 미구현 기능 fallback 정책

### 원칙
미구현 기능은 반드시 사람 친화 문장으로 응답해.

### fallback 문구 표준안
- "그건 아직 구현 안 됐어."
- "아직 그 기능은 연결 안 됐어."
- "그 요청은 아직 처리 못 해."

### 금지
- raw exception 읽기
- UUID 읽기
- JSON 읽기
- stack trace 읽기

---

## Aqua-DCS 포함 처리 원칙

Follow-up queue는 Personal_Service만 위한 기능이 아니야.
Aqua-DCS 짧은 후속 질문도 받아야 해.

예:
- "지금 몇 시야"
- "오늘 날씨는"
- "지금 어항 몇 도야"

처리 순서:
1. Jarvis가 queue 적재
2. routeCandidate 부여
3. OpenClaw가 domain route 확정
4. Personal_Service / Aqua-DCS / Home_IOT 호출
5. Pepper가 순차 응답

---

## 리스크 포인트

### 1. Pepper 자기 음성 재인식
TTS 출력이 STT로 다시 들어오면 안 돼.
에코 캔슬 또는 TTS active suppression 필요.

### 2. 과도한 queue 적체
사용자가 빠르게 많이 말하면 queue가 길어질 수 있어.
최대 queue 길이 제한 필요.

### 3. stale follow-up
발화 끝난 후 너무 늦게 들어온 질문은 일반 요청으로 돌려야 해.

### 4. long-running domain response
Aqua-DCS 응답이 느리면 follow-up 전체가 밀릴 수 있어.
타임아웃/중간응답 정책 필요.

---

## 구현 우선순위

### 우선순위 1
- speaking start / end 이벤트 연결
- 5초 follow-up window
- queue 적재
- queue 순차 처리

### 우선순위 2
- unsupported fallback 통일
- dedupe
- routeCandidate 힌트

### 우선순위 3
- trace 묶음
- 우선순위 큐
- partial merge

---

## 성공 조건
아래가 되면 1차 성공이야.

1. Pepper가 말하기 시작하면 follow-up window 열림
2. Pepper가 말하는 도중 질문 들어오면 queue에 들어감
3. Pepper가 말 끝나면 queue 질문을 이어서 처리함
4. 발화 종료 후 5초 안 질문도 같은 흐름으로 처리함
5. 시간/날씨/알람/Aqua-DCS 요청이 섞여도 순서대로 답함
6. 미구현 기능은 자연스럽게 못 한다고 말함

---

## 다음 액션
다음 단계는 이거야:
1. Jarvis 프로젝트 구조 읽기
2. speaking / STT / dispatcher 관련 파일 찾기
3. 실제 수정 파일 목록 확정
4. Phase 1 구현 시작
